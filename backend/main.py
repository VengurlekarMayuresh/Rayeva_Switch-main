"""Rayeva Circularity AI - FastAPI backend.

Flow: scan -> audit (ISO 14021) -> swap (Supabase catalog) -> pickup (+tokens) -> certificate
Gemini is used when GEMINI_API_KEY is set; otherwise a deterministic rule engine keeps the demo working.
Supabase is used when SUPABASE_URL + SUPABASE_SERVICE_KEY are set; otherwise seed data + in-memory store.
"""
import asyncio
import base64
import ipaddress
import json
import os
from pathlib import Path
import random
import re
import socket
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")
PRODUCTS_TABLE = os.getenv("PRODUCTS_TABLE", "product_details")
SITE_BASE_URL = os.getenv("SITE_BASE_URL", "https://www.rayeva.com").rstrip("/")
PRODUCT_COLS = (
    "id,name,description,price,category,sub_category,images,status,is_verified,plastic_percent,"
    "plastic_free_package,eco_tags,product_id,b2b_moq,product_type,is_visible,is_b2c_visible,is_b2b_visible"
)
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "*")
TOKENS_PER_PICKUP = 50

app = FastAPI(title="Rayeva Circularity AI")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if FRONTEND_ORIGIN == "*" else [o.strip() for o in FRONTEND_ORIGIN.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------- Supabase (REST)

def sb_on() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def sb_headers(extra=None):
    h = {"apikey": SUPABASE_KEY, "Content-Type": "application/json"}
    if SUPABASE_KEY.startswith("eyJ"):  # legacy JWT keys also go in Authorization; new sb_secret_ keys must not
        h["Authorization"] = f"Bearer {SUPABASE_KEY}"
    h.update(extra or {})
    return h


async def sb_select(table, params):
    if not sb_on():
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get(f"{SUPABASE_URL}/rest/v1/{table}", params=params, headers=sb_headers())
            r.raise_for_status()
            return r.json()
    except Exception as e:  # noqa: BLE001
        print("supabase select failed:", e)
        return None


async def sb_insert(table, row):
    if not sb_on():
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(
                f"{SUPABASE_URL}/rest/v1/{table}", json=row, headers=sb_headers({"Prefer": "return=representation"})
            )
            r.raise_for_status()
            return r.json()
    except Exception as e:  # noqa: BLE001
        print("supabase insert failed:", e)
        return None


async def sb_rpc(fn, args):
    if not sb_on():
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(f"{SUPABASE_URL}/rest/v1/rpc/{fn}", json=args, headers=sb_headers())
            r.raise_for_status()
            return r.json()
    except Exception as e:  # noqa: BLE001
        print("supabase rpc failed:", e)
        return None


# in-memory fallbacks (only used when Supabase is not configured / fails)
MEM_WALLETS: dict[str, int] = {}
MEM_CERTS: dict[str, dict] = {}

# ---------------------------------------------------------------- Gemini

GEMINI_FALLBACKS = [
    m.strip() for m in os.getenv(
        "GEMINI_FALLBACK_MODELS",
        "gemini-flash-latest,gemini-2.5-flash,gemini-3.1-flash-lite,gemini-2.5-flash-lite",
    ).split(",") if m.strip()
]


async def gemini_json(prompt, image_bytes=None, mime=None):
    if not GEMINI_KEY:
        return None
    parts = [{"text": prompt}]
    if image_bytes:
        parts.append({"inline_data": {"mime_type": mime or "image/jpeg", "data": base64.b64encode(image_bytes).decode()}})
    body = {"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}}
    models = [GEMINI_MODEL] + [m for m in GEMINI_FALLBACKS if m != GEMINI_MODEL]
    async with httpx.AsyncClient(timeout=60) as c:
        for model in models:
            for attempt in range(2):
                try:
                    r = await c.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                        json=body,
                        headers={"x-goog-api-key": GEMINI_KEY},
                    )
                    r.raise_for_status()
                    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    print(f"gemini OK with {model}")
                    return json.loads(text)
                except httpx.HTTPStatusError as e:
                    code = e.response.status_code
                    print(f"gemini {model} -> HTTP {code}")
                    if code in (429, 503) and attempt == 0:
                        await asyncio.sleep(2)
                        continue
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"gemini {model} failed: {type(e).__name__}")
                    break
    return None


# ---------------------------------------------------------------- Benchmarks / seed data

BENCHMARKS = {
    "pet": {
        "product_name": "Standard PET Beverage Bottle",
        "category": "bottle",
        "materials": [
            {"name": "PET", "percent": 88},
            {"name": "PVC shrink sleeve", "percent": 7},
            {"name": "HDPE cap", "percent": 5},
        ],
        "claims": ["100% Eco-Friendly", "100% Recyclable"],
        "multilayer": True,
    },
    "book": {
        "product_name": "Plastic Spiral-Bound Poly Notebook",
        "category": "notebook",
        "materials": [
            {"name": "Paper", "percent": 82},
            {"name": "PVC spiral coil", "percent": 10},
            {"name": "Plastic laminated cover", "percent": 8},
        ],
        "claims": ["Eco-Kraft Paper", "Natural & Biodegradable"],
        "multilayer": True,
    },
    "brush": {
        "product_name": "Generic 'Bamboo' Toothbrush",
        "category": "toothbrush",
        "materials": [
            {"name": "Bamboo handle", "percent": 62},
            {"name": "Nylon-6 bristles", "percent": 33},
            {"name": "Adhesive and staple wire", "percent": 5},
        ],
        "claims": ["Zero Waste", "100% Natural Wooden Toothbrush"],
        "multilayer": True,
    },
}

SEED_PRODUCTS = [
    {"id": "seed-1", "name": "Rayeva Pure Glass Circular Bottle", "category": "bottle", "price": 199,
     "description": "Cradle-to-cradle certified soda-lime glass bottle with silicone drop shield, built for the Rayeva return-and-sanitize loop.",
     "plastic_saved_kg": 14.2, "co2_saved_kg": 31.8, "certified": True},
    {"id": "seed-2", "name": "Rayeva Seed-Embedded Circular Journal", "category": "notebook", "price": 249,
     "description": "Recycled cotton-rag paper, soy ink and a plantable wildflower seed-paper cover. Zero plastic.",
     "plastic_saved_kg": 8.6, "co2_saved_kg": 19.4, "certified": True},
    {"id": "seed-3", "name": "Rayeva Modular Castor-Bean Head Brush", "category": "toothbrush", "price": 149,
     "description": "Bio-based castor-oil bristles, reusable aluminium handle and a snap-off compostable head.",
     "plastic_saved_kg": 3.2, "co2_saved_kg": 9.5, "certified": True},
    {"id": "seed-4", "name": "Rayeva Organic Cotton Carry Bag", "category": "bag", "price": 129,
     "description": "GOTS-style organic cotton tote that replaces roughly 500 single-use bags over its life.",
     "plastic_saved_kg": 5.0, "co2_saved_kg": 6.1, "certified": True},
    {"id": "seed-5", "name": "Rayeva Steel Tiffin Container", "category": "container", "price": 349,
     "description": "Food-grade stainless steel, plastic-free, lifetime reusable.",
     "plastic_saved_kg": 6.8, "co2_saved_kg": 12.0, "certified": True},
]

DEFAULT_IMPACT = {"bottle": (14.2, 31.8), "notebook": (8.6, 19.4), "toothbrush": (3.2, 9.5)}


def first_image(row: dict):
    for k in ("images", "image_url", "image", "thumbnail", "featured_image"):
        v = row.get(k)
        if isinstance(v, str) and v.strip().startswith("["):
            try:
                v = json.loads(v)
            except Exception:  # noqa: BLE001
                pass
        if isinstance(v, list) and v:
            v = v[0]
        if isinstance(v, dict):
            v = v.get("url") or v.get("src")
        if isinstance(v, str) and v.startswith("http"):
            return v
    return None


def slugify(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (t or "").lower()).strip("-")


def _num(v):
    """Safely turn 98, '98' or '100%' into a float."""
    try:
        if isinstance(v, (int, float)):
            return float(v)
        s = str(v).replace("%", "").strip()
        return float(s) if s else 0.0
    except (ValueError, TypeError):
        return 0.0


def parse_moq(v) -> int:
    """b2b_moq can be 50000, '50000' or a JSON string like '{"range": "101-500", "value": 120}'."""
    try:
        if isinstance(v, str) and v.strip().startswith("{"):
            v = json.loads(v).get("value")
        elif isinstance(v, dict):
            v = v.get("value")
        return int(float(v or 0))
    except (TypeError, ValueError, AttributeError):
        return 0


VISIBILITY_COLS = ("is_visible", "is_b2c_visible", "is_b2b_visible")


def is_live(row: dict) -> bool:
    """True if the product is shown on the Rayeva site (any visibility flag is true).
    If the table has none of these columns, we cannot tell, so treat it as live."""
    flags = [row.get(k) for k in VISIBILITY_COLS if k in row]
    if not flags:
        return True
    return any(f is True or str(f).lower() == "true" for f in flags)


def eco_badges(tags):
    if not isinstance(tags, dict):
        return []
    items = [(k, v) for k, v in tags.items() if isinstance(v, dict) and v.get("active") and _num(v.get("rate")) > 0]
    items.sort(key=lambda kv: _num(kv[1].get("rate")), reverse=True)
    return [{"label": k.replace("_", " ").title(), "rate": _num(v.get("rate"))} for k, v in items[:4]]


def normalize_product(row: dict) -> dict:
    """Map YOUR Supabase columns (product_details) to what the frontend expects."""
    cat = row.get("category") or "generic"
    name = row.get("name") or row.get("title") or "Rayeva product"
    d_plastic, d_co2 = DEFAULT_IMPACT.get(cat, (4.0, 8.0))
    pid = row.get("product_id")
    moq = parse_moq(row.get("b2b_moq"))
    ptype = str(row.get("product_type") or "").strip().lower()
    # bulk/corporate products live under /corporate/products/<product_id>
    is_b2b = ptype == "b2b" or cat == "Sustainable Packaging" or (ptype != "b2c" and moq > 0)
    if pid and is_b2b:
        link = f"{SITE_BASE_URL}/corporate/products/{pid}"
    elif pid:
        link = f"{SITE_BASE_URL}/product/{slugify(name)}/{pid}"
    else:
        link = row.get("url") or row.get("product_url")
    return {
        "id": row.get("id"),
        "name": name,
        "description": (row.get("description") or "")[:400],
        "price": row.get("price"),
        "image_url": first_image(row),
        "url": link,
        "category": cat,
        "plastic_saved_kg": float(row.get("plastic_saved_kg") or d_plastic),
        "co2_saved_kg": float(row.get("co2_saved_kg") or d_co2),
        "impact_estimated": row.get("plastic_saved_kg") is None,
        "is_b2b": is_b2b,
        "moq": moq or None,
        "plastic_percent": row.get("plastic_percent"),
        "plastic_free_percent": row.get("plastic_free_package"),
        "eco_badges": eco_badges(row.get("eco_tags")),
        "certified": bool(row.get("is_verified", row.get("certified", True))),
    }


# ---------------------------------------------------------------- Scan

def is_public_url(url: str) -> bool:
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.hostname:
            return False
        for info in socket.getaddrinfo(p.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
        return True
    except Exception:  # noqa: BLE001
        return False


async def fetch_image(url: str):
    """If the URL is a direct image, return (bytes, mime); otherwise (None, None)."""
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as c:
        r = await c.get(url)
    ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
    if ctype.startswith("image/") and len(r.content) <= 8_000_000:
        return r.content, ctype
    return None, None


async def fetch_page_text(url: str) -> str:
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 RayevaBot"}) as c:
        r = await c.get(url)
        html = r.text[:400_000]
    html = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", html)
    title = re.search(r"(?is)<title>(.*?)</title>", html)
    metas = re.findall(r'(?is)<meta[^>]+(?:description|og:description)[^>]+content="([^"]+)"', html)
    body = re.sub(r"<[^>]+>", " ", html)
    body = re.sub(r"\s+", " ", body)[:5000]
    return f"TITLE: {title.group(1).strip() if title else ''}\nMETA: {' '.join(metas)}\nTEXT: {body}"


SCAN_PROMPT = """You are a packaging analyst. From the input, extract the product's packaging facts.
Return ONLY JSON with this exact shape:
{"product_name": str,
 "category": one of ["bottle","notebook","toothbrush","bag","container","generic"],
   // "bottle": ANY beverage pack (bottle, can, carton, soda, juice, water).
   // "container": ANY food or snack packaging (chips/snack packets, wrappers, sachets, pouches, tubs, boxes, tiffins).
   // "bag": ONLY carry/shopping/tote bags that a person carries things in. NEVER use "bag" for packaging of a food product.
   // "notebook": paper stationery. "toothbrush": oral-care items.
 "search_terms": [str],   // 3-6 short lowercase keywords for a reusable, plastic-free replacement of this item,
                           // e.g. soda can: ["bottle","steel bottle","tumbler"]; chips/snack packet: ["tiffin","container","lunch box","steel container","jar"]; plastic carry bag: ["tote","jute","cotton bag"]
 "same_item_terms": [str], // 2-5 lowercase keywords naming what the product ITSELF is, e.g. chips packet: ["chips","potato chips","snack"]; soda can: ["soda","cola","cold drink"]; notebook: ["notebook","notepad"]
 "materials": [{"name": str, "percent": number}],   // best estimate, percents sum to ~100
 "claims": [str],                                    // every eco / sustainability claim printed or written
 "multilayer": bool}                                  // true if composite / laminated / mixed-material packaging
Do not invent claims that are not present."""


def clean_scan(d: dict, engine: str) -> dict:
    mats = [m for m in d.get("materials", []) if isinstance(m, dict) and m.get("name")]
    return {
        "product_name": d.get("product_name") or "Unknown product",
        "category": d.get("category") if d.get("category") in {"bottle", "notebook", "toothbrush", "bag", "container"} else "generic",
        "materials": mats or [{"name": "Unidentified plastic", "percent": 100}],
        "claims": [str(c) for c in d.get("claims", [])][:8],
        "multilayer": bool(d.get("multilayer")),
        "search_terms": [str(t).lower().strip() for t in d.get("search_terms", []) if str(t).strip()][:6],
        "same_item_terms": [str(t).lower().strip() for t in d.get("same_item_terms", []) if str(t).strip()][:5],
        "engine": engine,
    }


def heuristic_category(text: str) -> str:
    t = text.lower()
    for cat, keys in {
        "bottle": ["bottle", "flask", "tumbler", "soda", "cola", "beverage", "juice", "drink"], "notebook": ["notebook", "diary", "journal"],
        "toothbrush": ["toothbrush", "tooth brush"], "container": ["container", "tiffin", "lunch box", "chips", "snack", "wrapper", "packet", "sachet", "pouch"], "bag": ["tote", "carry bag", "shopping bag", "bag"],
    }.items():
        if any(k in t for k in keys):
            return cat
    return "generic"


@app.post("/api/scan")
async def scan(file: UploadFile | None = File(None), url: str = Form(""), benchmark: str = Form("")):
    if file is not None:
        data = await file.read()
        if len(data) > 8_000_000:
            raise HTTPException(413, "Image too large (max 8 MB)")
        res = await gemini_json(SCAN_PROMPT, data, file.content_type)
        if res:
            return clean_scan(res, "gemini-vision")
        raise HTTPException(
            503, "Vision engine unavailable. Set GEMINI_API_KEY in backend/.env, or use a benchmark item / product URL."
        )
    if url:
        if not is_public_url(url):
            raise HTTPException(400, "Please provide a valid public http(s) product URL")

        # 1) Direct image link (.jpg / .png / .webp ...) -> send the picture to Gemini vision
        try:
            img, mime = await fetch_image(url)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(400, f"Could not open that URL: {e}")
        if img:
            res = await gemini_json(SCAN_PROMPT, img, mime)
            if res:
                return clean_scan(res, "gemini-vision")
            raise HTTPException(503, "Vision engine unavailable right now. Try again in a minute.")

        # 2) Normal web page -> read its text
        try:
            text = await fetch_page_text(url)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(400, f"Could not open that URL: {e}")
        res = await gemini_json(SCAN_PROMPT + "\n\nPAGE:\n" + text)
        if res:
            return clean_scan(res, "gemini-text")
        claims = [w for w in ["eco-friendly", "recyclable", "biodegradable", "natural", "sustainable", "zero waste", "compostable"] if w in text.lower()]
        title = text.split("\n")[0].replace("TITLE:", "").strip() or url
        return clean_scan(
            {"product_name": title[:90], "category": heuristic_category(title), "claims": [c.title() for c in claims], "multilayer": "plastic" in text.lower()},
            "rules",
        )
    if benchmark in BENCHMARKS:
        return {**BENCHMARKS[benchmark], "engine": "benchmark"}
    raise HTTPException(400, "Upload a photo, paste a URL or choose a benchmark item")


# ---------------------------------------------------------------- Audit (ISO 14021)

LEGAL_IN = "Misleading environmental claims can attract action under the Consumer Protection Act, 2019 and the CCPA Greenwashing Guidelines (2024), and breach the ASCI green-claims code."
VAGUE = ["eco-friendly", "eco friendly", "green", "planet friendly", "earth friendly", "environment friendly", "sustainable", "natural", "zero waste", "zero-waste", "eco "]
COMPOSITE_KEYS = ["pvc", "laminat", "multi-layer", "multilayer", "nylon", "adhesive", "sleeve", "foil", "polystyrene", "composite"]


def rule_audit(scan: dict) -> dict:
    mats = " ".join(m["name"].lower() for m in scan.get("materials", []))
    composite = scan.get("multilayer") or any(k in mats for k in COMPOSITE_KEYS)
    has_plastic = any(k in mats for k in ["pet", "pvc", "hdpe", "ldpe", "pp", "nylon", "plastic", "polystyrene"])
    seen, violations, score = set(), [], 0

    def add(claim, clause, title, issue, pts):
        nonlocal score
        if (claim, clause) in seen:
            return
        seen.add((claim, clause))
        score += pts
        violations.append({"claim": claim, "clause": clause, "title": title, "issue": issue, "legal_risk": LEGAL_IN})

    for claim in scan.get("claims", []):
        c = claim.lower() + " "
        if any(v in c for v in VAGUE):
            add(claim, "ISO 14021 Clause 5.3 (vague or non-specific claims)", "VAGUE ENVIRONMENTAL CLAIM",
                f"'{claim}' is a broad claim with no specific, verifiable attribute behind it. ISO 14021 requires claims to be specific and substantiated.", 25)
        if "recycl" in c and composite:
            add(claim, "ISO 14021 Clause 7.7 (recyclable claims)", "UNQUALIFIED RECYCLABILITY CLAIM",
                "Mixed-material parts (e.g. shrink sleeve, laminate, adhesive) can block sorting and recycling in practice, so an unqualified recyclable claim is not supported.", 35)
        if any(k in c for k in ["biodegrad", "compost", "natural"]) and composite:
            add(claim, "ISO 14021 Clause 7.2 (degradability) / 7.1 (compostable)", "UNSUBSTANTIATED DEGRADABILITY CLAIM",
                "Non-degradable components (PVC, nylon, laminate or synthetic adhesive) are present, so the claim holds only for part of the product and must be qualified.", 30)
        if ("plastic free" in c or "plastic-free" in c) and has_plastic:
            add(claim, "ISO 14021 Clause 5.3 / 5.7 (substantiation)", "FALSE PLASTIC-FREE CLAIM",
                "Plastic components were detected in the material composition.", 40)
    score = min(100, score)
    verdict = "non_compliant" if score >= 55 else "needs_substantiation" if score >= 20 else "compliant"
    summary = (
        "No misleading claims detected against the checked ISO 14021 rules."
        if not violations else f"{len(violations)} claim(s) cannot be substantiated against ISO 14021 for this material composition."
    )
    return {"verdict": verdict, "greenwash_score": score, "violations": violations, "summary": summary, "engine": "rules"}


AUDIT_PROMPT = """You are an environmental-claims auditor applying ISO 14021:2016 (self-declared environmental claims).
Given the scanned product JSON, check each claim against the product's actual material composition.
Return ONLY JSON:
{"verdict": "compliant" | "needs_substantiation" | "non_compliant",
 "greenwash_score": integer 0-100 (100 = worst greenwashing),
 "summary": str,
 "violations": [{"claim": str, "clause": str, "title": str (UPPERCASE short label), "issue": str, "legal_risk": str}]}
Be conservative: only flag claims that genuinely conflict with the composition or are vague/unqualified.
Mention Indian context (Consumer Protection Act 2019, CCPA Greenwashing Guidelines 2024, ASCI) in legal_risk.
PRODUCT:
"""


class ScanBody(BaseModel):
    scan: dict


@app.post("/api/audit")
async def audit(body: ScanBody):
    res = await gemini_json(AUDIT_PROMPT + json.dumps(body.scan))
    if res and "verdict" in res:
        res.setdefault("violations", [])
        res.setdefault("greenwash_score", 0)
        res["engine"] = "gemini"
        return res
    return rule_audit(body.scan)


# ---------------------------------------------------------------- Swap (Supabase catalog)

async def fetch_products(extra: dict, limit: str = "40"):
    """Read-only SELECT on your products table: active AND live-on-site products only
    (hidden / draft products are never returned)."""
    params = {
        "select": PRODUCT_COLS,
        "status": "eq.active",
        "and": "(or(is_visible.eq.true,is_b2c_visible.eq.true,is_b2b_visible.eq.true))",
        "limit": limit,
        **extra,
    }
    rows = await sb_select(PRODUCTS_TABLE, params)
    if rows is None:  # a column differs in your table -> retry with select=* and no server-side filters
        params["select"] = "*"
        params.pop("status", None)
        params.pop("and", None)
        rows = await sb_select(PRODUCTS_TABLE, params)
    if rows is None:
        return None
    return [r for r in rows if is_live(r)]  # safety net: also filter in Python


@app.get("/api/products")
async def products(category: str = "", limit: int = 20):
    rows = await fetch_products({"category": f"eq.{category}"} if category else {}, str(limit))
    if rows is None:
        rows = [p for p in SEED_PRODUCTS if not category or p["category"] == category]
        return {"source": "seed", "products": rows}
    return {"source": "supabase", "products": [normalize_product(r) for r in rows]}


SEARCH_WORDS = {
    "bottle": ["bottle", "flask", "tumbler"],
    "notebook": ["notebook", "notepad", "diary", "journal"],
    "toothbrush": ["toothbrush", "tooth brush", "dental"],
    "bag": ["tote", "jute", "cotton bag", "carry bag", "shopping bag", "bag"],
    "container": ["container", "tiffin", "lunch box", "jar", "storage"],
}
FALLBACK_CATEGORY = "Sustainable Packaging"
FASHION_WORDS = ["leather", "sling", "wallet", "purse", "handbag", "clutch"]
PLASTIC_WORDS = ["plastic", "pet", "pvc", "hdpe", "ldpe", "nylon", "polyester", "polystyrene", "poly "]


def is_real_product(r: dict) -> bool:
    name = (r.get("name") or r.get("title") or "").strip().lower()
    return bool(name) and not name.startswith("test") and r.get("category") != "generic"


def NO_MATCH(source="supabase"):
    return {"source": source, "product": None, "alternatives": [],
            "message": "No suitable Rayeva alternative found for this item yet."}


SWAP_PROMPT = """You are a sustainability shopping assistant for Rayeva, an eco-friendly marketplace.
A customer scanned this item:
__SCAN__

Below is a numbered list of Rayeva catalog products. Choose the best Rayeva replacement, in this order of preference:
1. A product of the SAME KIND as the scanned item (e.g. scanned chips -> a Rayeva chips or snack product; scanned notebook -> a Rayeva notebook). Rayeva products usually have cleaner ingredients and better packaging.
2. Otherwise a reusable / plastic-free product that clearly replaces the item or its single-use packaging.
STRICT RULES:
- Never pick a product serving a different purpose (no handbag for a snack, no toothbrush for a bottle).
- Do not pick the same product the customer scanned.
- If nothing is a sensible replacement, return "best": null. A wrong suggestion is worse than no suggestion.
Return ONLY JSON: {"best": number or null, "alternatives": [up to 2 numbers], "reason": "one short sentence on why it is a fitting swap"}

CATALOG:
__CATALOG__
"""


def _valid_idx(v, n):
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= n


def _clean_terms(terms):
    out = []
    for t in terms or []:
        t = re.sub(r"[^a-z0-9 \-]", "", str(t).lower()).strip()
        if len(t) >= 3 and t not in out:
            out.append(t)
    return out


async def search_catalog(terms, limit="60"):
    """Server-side search in YOUR products table (read-only) so the right items are found even in a big catalog."""
    if not terms:
        return []
    cond = ",".join(f"name.ilike.*{t}*,description.ilike.*{t}*" for t in terms)
    return await fetch_products({"or": f"({cond})"}, limit) or []


@app.post("/api/swap")
async def swap(body: ScanBody):
    cat = body.scan.get("category", "generic")
    same = _clean_terms(body.scan.get("same_item_terms", []))
    alt = [t for t in _clean_terms(list(body.scan.get("search_terms", [])) + SEARCH_WORDS.get(cat, [])) if t not in same]
    source = "supabase"

    rows = (await search_catalog(same)) + (await search_catalog(alt))
    if not rows and sb_on():
        rows = await fetch_products({}, "200") or []
    if not rows and not sb_on():
        source = "seed"
        rows = [p for p in SEED_PRODUCTS if p["category"] == cat] or SEED_PRODUCTS

    seen_ids, uniq = set(), []
    for r in rows:
        k = r.get("id") or r.get("name")
        if k not in seen_ids:
            seen_ids.add(k)
            uniq.append(r)
    rows = [r for r in uniq if is_real_product(r)] or uniq
    prods = [normalize_product(r) for r in rows]
    prods = [p for p in prods if p["certified"]] or prods

    scanned_name = str(body.scan.get("product_name", "")).strip().lower()
    prods = [p for p in prods if p["name"].strip().lower() != scanned_name] or prods  # never swap an item for itself

    def match(p):
        name, desc = p["name"].lower(), p["description"].lower()
        m = sum(5 for w in same if w in name) + sum(2 for w in same if w in desc)
        m += sum(3 for w in alt if w in name) + sum(1 for w in alt if w in desc)
        return m

    def score(p):
        s = match(p)
        if p["category"] == FALLBACK_CATEGORY:
            s += 1
        if p.get("plastic_percent") == 0:
            s += 1
        if p.get("image_url"):
            s += 1
        if p.get("is_b2b"):
            s -= 1
        if any(w in p["name"].lower() for w in FASHION_WORDS):
            s -= 6
        return s

    prods.sort(key=score, reverse=True)
    cands = prods[:60]
    if not cands:
        return NO_MATCH(source)

    chosen, alts, reason = None, [], None
    if GEMINI_KEY:
        catalog = "\n".join(f"{i + 1}. {p['name']} | {p['category']} | {p['description'][:110]}" for i, p in enumerate(cands))
        scan_brief = json.dumps({k: body.scan.get(k) for k in ("product_name", "category", "materials", "claims")})
        res = await gemini_json(SWAP_PROMPT.replace("__SCAN__", scan_brief).replace("__CATALOG__", catalog))
        if isinstance(res, dict) and "best" in res:
            best = res.get("best")
            if not _valid_idx(best, len(cands)):
                return NO_MATCH(source)
            chosen = cands[best - 1]
            alts = [cands[i - 1] for i in res.get("alternatives", []) if _valid_idx(i, len(cands)) and i != best][:2]
            reason = res.get("reason")
    if chosen is None:  # Gemini unavailable -> strict keyword fallback (no random picks)
        matched = [p for p in cands if match(p) > 0]
        if not matched:
            return NO_MATCH(source)
        chosen, alts = matched[0], matched[1:3]

    picked = [chosen] + alts
    for p in picked:
        if p.get("impact_estimated") and cat in DEFAULT_IMPACT:
            p["plastic_saved_kg"], p["co2_saved_kg"] = DEFAULT_IMPACT[cat]
    mats = " ".join(str(m.get("name", "")).lower() for m in body.scan.get("materials", []) if isinstance(m, dict))
    if not any(k in mats for k in PLASTIC_WORDS):  # scanned item has no plastic -> no plastic / CO2 savings claim
        for p in picked:
            p["plastic_saved_kg"], p["co2_saved_kg"] = 0.0, 0.0
    chosen["swap_reason"] = reason
    return {"source": source, "product": chosen, "alternatives": alts}


# ---------------------------------------------------------------- Wallet, pickup, certificate

@app.get("/api/wallet/{user_id}")
async def wallet(user_id: str):
    rows = await sb_select("circ_wallets", {"select": "balance", "user_id": f"eq.{user_id}"})
    if rows is not None:
        return {"balance": rows[0]["balance"] if rows else 0}
    return {"balance": MEM_WALLETS.get(user_id, 0)}


class PickupIn(BaseModel):
    user_id: str
    date: str
    slot: str
    name: str
    phone: str
    address: str
    item: str | None = None
    category: str | None = None


@app.post("/api/pickups")
async def book_pickup(p: PickupIn):
    if len(re.sub(r"\D", "", p.phone)) < 10:
        raise HTTPException(400, "Enter a valid phone number")
    if len(p.address.strip()) < 10:
        raise HTTPException(400, "Enter a complete pickup address")
    tracking = "RAY-" + str(random.randint(100000, 999999))
    await sb_insert("circ_pickups", {
        "tracking_id": tracking, "user_id": p.user_id, "pickup_date": p.date, "slot": p.slot, "name": p.name,
        "phone": p.phone, "address": p.address, "item": p.item, "category": p.category, "status": "scheduled",
    })
    balance = await sb_rpc("circ_credit_tokens", {"p_user": p.user_id, "p_amount": TOKENS_PER_PICKUP})
    if balance is None:
        MEM_WALLETS[p.user_id] = MEM_WALLETS.get(p.user_id, 0) + TOKENS_PER_PICKUP
        balance = MEM_WALLETS[p.user_id]
    return {"tracking_id": tracking, "tokens_awarded": TOKENS_PER_PICKUP, "balance": balance}


class CertIn(BaseModel):
    user_id: str
    scan: dict
    audit: dict
    swap_product: dict
    tracking_id: str


@app.post("/api/certificates")
async def issue_certificate(c: CertIn):
    cert_no = f"CERT-{datetime.now().year}-RAYEVA-{random.randint(100000, 999999)}"
    cert = {
        "cert_no": cert_no,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "user_id": c.user_id,
        "tracking_id": c.tracking_id,
        "replaced_product": c.scan.get("product_name"),
        "replacement_product": c.swap_product.get("name") or None,
        "greenwash_score": c.audit.get("greenwash_score"),
        "violations": len(c.audit.get("violations", [])),
        "plastic_saved_kg": c.swap_product.get("plastic_saved_kg") or 0,
        "co2_saved_kg": c.swap_product.get("co2_saved_kg") or 0,
        "note": "Impact figures are annual estimates based on Rayeva catalog life-cycle data.",
    }
    saved = await sb_insert("circ_certificates", {"cert_no": cert_no, "user_id": c.user_id, "payload": cert})
    if saved is None:
        MEM_CERTS[cert_no] = cert
    return cert


@app.get("/api/certificates/{cert_no}")
async def get_certificate(cert_no: str):
    rows = await sb_select("circ_certificates", {"select": "payload", "cert_no": f"eq.{cert_no}"})
    if rows:
        return rows[0]["payload"]
    if cert_no in MEM_CERTS:
        return MEM_CERTS[cert_no]
    raise HTTPException(404, "Certificate not found")


@app.get("/api/health")
async def health():
    return {"ok": True, "version": "v7-visible-only", "gemini": bool(GEMINI_KEY), "supabase": sb_on(), "model": GEMINI_MODEL}


# ---------------------------------------------------------------- Static frontend (single-service hosting)

DIST_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if DIST_DIR.is_dir():
    assets_dir = DIST_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(404, "Not Found")
        dist_root = DIST_DIR.resolve()
        if full_path:
            candidate = (dist_root / full_path).resolve()
            if candidate.is_relative_to(dist_root) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(dist_root / "index.html")