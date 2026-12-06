# Rayeva Circularity AI

Alag feature website: **React + Vite** frontend, **Python (FastAPI)** backend, **Supabase** products.

Flow: Home → **Feature** button → `/circularity` → Scan → Verify (ISO 14021) → Swap → Recycle pickup → ESG Certificate (`/certificate/:id`)

## 1. Supabase
1. Supabase → SQL Editor → `supabase/schema_safe.sql` run karo.
   - Ye file tumhari `products` table ko chhuti nahi, sirf 3 naye tables (`circ_*`) banati hai. Products sirf READ hote hain.
2. Agar tumhare column names alag hain (jaise `title`, `image`), `backend/main.py` ka `normalize_product()` edit karo.
3. Settings → API se `Project URL` aur **service_role key** lo (key sirf backend `.env` mein, kabhi frontend mein nahi).

## 2. Backend
```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # keys bharo
uvicorn main:app --reload --port 8000
```
- `GEMINI_API_KEY` (aistudio.google.com se free key): photo/URL se real packaging scan + AI audit.
- Bina Gemini key ke benchmark items (bottle/notebook/toothbrush) + rule-based ISO audit chalta hai. Photo upload ke liye key zaroori hai.
- Bina Supabase keys ke seed products + in-memory data chalta hai (restart pe reset).

Check: http://localhost:8000/api/health

## 3. Frontend
```bash
cd frontend
npm install
npm run dev      # http://localhost:5173
```
Dev mein `/api` automatically `localhost:8000` pe proxy hota hai. Production mein `VITE_API_URL` set karo aur backend `FRONTEND_ORIGIN` mein frontend ka URL daalo.

## Existing Rayeva website mein jodna
`frontend/src/pages/Home.jsx` ke `<Link to="/circularity">` ko apni main site ki Feature button se link kar do (ya is app ko subdomain par deploy karo).

## Notes
- User id abhi browser localStorage mein hai (`api.js` → `getUserId`). Real login ho to wahan apna Supabase auth user id do.
- Impact numbers (plastic/CO₂) products table ke `plastic_saved_kg` / `co2_saved_kg` se aate hain; certificate mein "estimate" likha hai.
