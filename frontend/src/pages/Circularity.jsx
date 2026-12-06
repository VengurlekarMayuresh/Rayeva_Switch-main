import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, getUserId } from '../api.js'
import { IconImage, IconCheck, IconSwap, IconTruck, IconFile, IconUploadCloud } from '../Icons.jsx'

const STEPS = ['Scan', 'Verify', 'Swap', 'Recycle', 'Report']
const BENCH = [
  ['pet', '🥤 PET Water Bottle'],
  ['book', '📓 Spiral Notebook'],
  ['brush', '🪥 "Natural" Toothbrush'],
]

function nextDates() {
  return [1, 2, 3].map((i) => {
    const d = new Date()
    d.setDate(d.getDate() + i)
    return d.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })
  })
}
const SLOTS = ['Morning (09:00 AM - 12:00 PM)', 'Afternoon (12:00 PM - 03:00 PM)', 'Evening (03:00 PM - 06:00 PM)']

export default function Circularity() {
  const userId = useRef(getUserId()).current
  const [mode, setMode] = useState('drop') // drop | cam
  const [file, setFile] = useState(null)
  const [url, setUrl] = useState('')
  const [bench, setBench] = useState('pet')
  const [running, setRunning] = useState(false)
  const [logs, setLogs] = useState([])
  const [error, setError] = useState('')

  const [scan, setScan] = useState(null)
  const [audit, setAudit] = useState(null)
  const [swap, setSwap] = useState(null)
  const [cart, setCart] = useState([])
  const [balance, setBalance] = useState(0)
  const [modal, setModal] = useState(null)
  const [pickup, setPickup] = useState(null)
  const [cert, setCert] = useState(null)
  const [toast, setToast] = useState('')

  const step = cert ? 5 : pickup ? 4 : swap ? 3 : audit ? 2 : 1
  const product = swap?.product || null // null when Rayeva has no suitable alternative

  useEffect(() => {
    api.wallet(userId).then((w) => setBalance(w.balance)).catch(() => {})
  }, [userId])

  const log = (text, cls = '') => setLogs((l) => [...l, { text, cls }])

  async function runAudit() {
    setRunning(true)
    setError('')
    setLogs([])
    setScan(null); setAudit(null); setSwap(null); setPickup(null); setCert(null)
    try {
      log('› Reading packaging: extracting materials and eco-claims...', 'accent')
      const useFile = mode === 'drop' ? file : null
      const s = await api.scan({
        file: useFile,
        url: useFile ? '' : url.trim(),
        benchmark: useFile || url.trim() ? '' : bench,
      })
      if (!s || !s.product_name) throw new Error('Invalid or empty scan response from API')
      setScan(s)
      const materialsList = s.materials?.map((m) => m.name).join(', ') || 'Materials detected'
      log(`› Detected: ${s.product_name} (${materialsList})`)
      log('› Cross-referencing claims against ISO 14021:2016...', 'warn')
      const a = await api.audit(s)
      setAudit(a)
      log(
        a.violations.length ? `› ${a.violations.length} violation(s) flagged. Greenwash score ${a.greenwash_score}/100` : '› No violations found',
        a.violations.length ? 'bad' : 'ok'
      )
      log('› Querying Rayeva certified catalog for a circular swap...', 'accent')
      const w = await api.swap(s)
      setSwap(w)
      if (w.product) log(`✓ Audit complete. Best swap: ${w.product.name}`, 'ok')
      else log('✓ Audit complete. No suitable Rayeva alternative for this item yet.', 'warn')
      setTimeout(() => document.getElementById('results')?.scrollIntoView({ behavior: 'smooth' }), 200)
    } catch (e) {
      setError(e.message)
      log('✗ ' + e.message, 'bad')
    } finally {
      setRunning(false)
    }
  }

  function addToCart() {
    if (!product || cart.find((p) => p.id === product.id)) return
    setCart((c) => [...c, product])
  }
  const inCart = !!product && cart.some((p) => p.id === product.id)

  return (
    <main className="wrap">
      <Link to="/" className="back">← Back to home</Link>

      <div className="top-nav">
        <div className="badge-live"><span /> {scan?.engine?.startsWith('gemini') ? 'Gemini Vision Engine Active' : 'Circularity Engine Active'}</div>
        <div className="top-pills">
          <div className="wallet-pill">🌱 Eco-Tokens: <span>{balance}</span></div>
          <div className="cart-chip">Cart: {cart.length} item{cart.length === 1 ? '' : 's'}</div>
        </div>
      </div>

      <div className="brand-card">
        <div className="header-row">
          <img src="/logo.svg" alt="Rayeva" className="brand-logo-img" />
          <div>
            <h1>Rayeva <span className="grad">Circularity AI</span></h1>
            <p className="subhead">Detect greenwashing in real time, compute the life-cycle carbon delta, and close the loop with doorstep recycling.</p>
          </div>
        </div>
        <div className="tags">
          <span className="tag">UN SDG 12: CIRCULAR ECONOMY</span>
          <span className="tag">ISO 14021 COMPLIANCE ENGINE</span>
          <span className="tag">ZERO-LANDFILL TAKEBACK</span>
        </div>
      </div>

      <div className="pipeline">
        {STEPS.map((t, i) => (
          <div key={t} className={'pipe-step' + (step === i + 1 ? ' active' : '')}>
            <span className="pipe-num">0{i + 1}</span>
            <div className="pipe-title">{t}</div>
          </div>
        ))}
      </div>

      {/* STEP 1 */}
      <section className="section-card">
        <h2 className="section-title"><IconImage /> 1. Inspect &amp; Audit Product</h2>
        <div className="scan-toggle-row">
          <button className={'tab-btn' + (mode === 'drop' ? ' active' : '')} onClick={() => setMode('drop')}>📁 Upload Label / Photo</button>
          <button className={'tab-btn' + (mode === 'cam' ? ' active' : '')} onClick={() => setMode('cam')}>📷 Live Camera Scanner</button>
        </div>

        {mode === 'drop' ? (
          <Dropzone file={file} setFile={setFile} />
        ) : (
          <Camera onCapture={(f) => { setFile(f); setMode('drop') }} />
        )}

        <input
          className="url-input"
          placeholder="Or paste product URL (Amazon, Flipkart, D2C store)..."
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />

        <div className="benchmarks">
          <span className="benchmarks-label">Or test benchmark reference items:</span>
          <div className="chip-group">
            {BENCH.map(([id, label]) => (
              <button key={id} className={'chip' + (bench === id && !file && !url ? ' selected' : '')} onClick={() => { setBench(id); setFile(null); setUrl('') }}>
                {label}
              </button>
            ))}
          </div>
        </div>

        <button className="btn-primary" disabled={running} onClick={runAudit}>
          {running ? 'Autonomous Agents Auditing...' : scan ? 'Re-Run Circularity Audit' : 'Run Autonomous Circularity Audit'}
        </button>
        {error && <p className="err">{error}</p>}
        {logs.length > 0 && (
          <div className="terminal">
            {logs.map((l, i) => <div key={i} className={'term-line ' + l.cls}>{l.text}</div>)}
          </div>
        )}
      </section>

      {scan && audit && swap && (
        <div id="results">
          {/* STEP 2 */}
          <section className="section-card">
            <h2 className="section-title"><IconCheck /> 2. ISO 14021 Compliance Audit</h2>
            <div className="scan-summary">
              <strong>{scan.product_name}</strong>
              <span>{scan.materials.map((m) => `${m.name} ${m.percent}%`).join(' · ')}</span>
              <span className="claims">Claims found: {scan.claims.length ? scan.claims.join(', ') : 'none'}</span>
            </div>
            <div className={'score-row ' + audit.verdict}>
              <div className="score-num">{audit.greenwash_score}<small>/100</small></div>
              <div>
                <div className="score-label">Greenwash Score · {audit.verdict.replace('_', ' ')}</div>
                <div className="score-sum">{audit.summary}</div>
              </div>
            </div>
            {audit.violations.map((v, i) => (
              <button key={i} className="audit-box audit-clickable" onClick={() => setModal(v)}>
                <div className="audit-header">
                  <span className="audit-title">{v.title}</span>
                  <span className="audit-score">FLAGGED</span>
                </div>
                <p className="audit-desc">{v.issue}</p>
                <div className="audit-hint">🔍 Inspect ISO 14021 clause &amp; legal risk →</div>
              </button>
            ))}
          </section>

          {/* STEP 3 */}
          <section className="section-card">
            <h2 className="section-title"><IconImage /> 3. Rayeva Certified Circular Alternative</h2>
            {product ? (
              <>
                <div className="swap-card">
                  <span className="swap-badge">Rayeva Certified Circular</span>
                  {product.image_url && <img className="swap-img" src={product.image_url} alt="" />}
                  <h3 className="swap-name">{product.name}</h3>
                  {product.swap_reason && <p className="swap-reason">💡 Why this swap: {product.swap_reason}</p>}
                  <p className="swap-why">{product.description}</p>
                  {product.eco_badges?.length > 0 && (
                    <div className="eco-badges">
                      {product.eco_badges.map((b) => <span key={b.label} className="eco-badge">{b.label} {b.rate}%</span>)}
                    </div>
                  )}
                  <div className="mini-metrics">
                    <span>♻️ {product.plastic_saved_kg} kg plastic saved / yr (est.)</span>
                    <span>🌍 {product.co2_saved_kg} kg CO₂ avoided / yr (est.)</span>
                    {product.is_b2b && <span>📦 Bulk / B2B · MOQ {product.moq}</span>}
                    {product.plastic_percent != null && <span>🧪 {product.plastic_percent}% plastic content</span>}
                  </div>
                  <div className="swap-meta">
                    <span className="swap-price">{product.price != null ? `₹${product.price}${product.is_b2b ? ' / piece (bulk)' : ''}` : ''}</span>
                    <div className="row-gap">
                      {product.url && <a className="btn-link" href={product.url} target="_blank" rel="noreferrer">View product</a>}
                      <button className="btn-swap" disabled={inCart} onClick={addToCart}>{inCart ? 'Added to Cart ✓' : 'Add to Swap Cart'}</button>
                    </div>
                  </div>
                </div>
                {swap.alternatives?.length > 0 && (
                  <p className="muted-note">Also in catalog: {swap.alternatives.map((a) => a.name).join(' · ')}</p>
                )}
              </>
            ) : (
              <div className="no-match">
                <strong>No matching Rayeva alternative yet</strong>
                <p>
                  We could not find a catalog product that genuinely replaces <b>{scan.product_name}</b>, so we are not suggesting a mismatch.
                  You can still recycle the old item with a doorstep pickup below and earn Eco-Tokens.
                </p>
              </div>
            )}
          </section>

          {/* STEP 4 */}
          <section className="section-card">
            <h2 className="section-title"><IconTruck /> 4. Doorstep Reverse Logistics &amp; Recycling</h2>
            {pickup ? (
              <div className="ok-box">
                ✓ Pickup confirmed for <b>{pickup.date}</b> ({pickup.slot}).<br />
                Tracking ID: <b>{pickup.tracking_id}</b> · +{pickup.tokens_awarded} Eco-Tokens added.
              </div>
            ) : (
              <PickupForm
                onDone={async (form) => {
                  const r = await api.pickup({ ...form, user_id: userId, item: scan.product_name, category: scan.category })
                  setBalance(r.balance)
                  setPickup({ ...form, ...r })
                  setToast(`🎉 +${r.tokens_awarded} Eco-Tokens credited to your wallet!`)
                  setTimeout(() => setToast(''), 3500)
                  const c = await api.certificate({
                    user_id: userId, scan, audit, swap_product: product || {}, tracking_id: r.tracking_id,
                  })
                  setCert(c)
                }}
              />
            )}
          </section>

          {/* STEP 5 */}
          <section className="section-card">
            <h2 className="section-title"><IconFile /> 5. Verified ESG Circularity Certificate</h2>
            {cert ? (
              <div className="cert-card">
                <div className="cert-header">
                  <div>
                    <span className="cert-id">{cert.cert_no}</span>
                    <h3>Circularity Impact Attestation</h3>
                  </div>
                  <span className="cert-badge">VERIFIED BY RAYEVA</span>
                </div>
                <div className="impact-grid">
                  <div className="impact-item"><span className="impact-val">{cert.plastic_saved_kg} kg</span><span className="impact-sub">Plastic Diverted / Year</span></div>
                  <div className="impact-item"><span className="impact-val">{cert.co2_saved_kg} kg</span><span className="impact-sub">CO₂ Reduced / Year</span></div>
                </div>
                <p className="cert-text">
                  {cert.replacement_product ? (
                    <>Replacing <b>{cert.replaced_product}</b> with <b>{cert.replacement_product}</b> and recycling the old item via pickup {cert.tracking_id}.</>
                  ) : (
                    <>Recycling <b>{cert.replaced_product}</b> via doorstep pickup {cert.tracking_id}.</>
                  )}
                  {' '}{cert.note}
                </p>
                <div className="row-gap">
                  <Link className="btn-secondary center" to={`/certificate/${cert.cert_no}`} target="_blank">Open / Print Certificate</Link>
                  <button className="btn-secondary" onClick={() => navigator.clipboard?.writeText(`${location.origin}/certificate/${cert.cert_no}`).then(() => setToast('Certificate link copied'))}>Copy share link</button>
                </div>
              </div>
            ) : (
              <p className="muted-note">Book the pickup in step 4 to earn tokens and generate your certificate.</p>
            )}
          </section>
        </div>
      )}

      {modal && (
        <div className="modal-overlay" onClick={() => setModal(null)}>
          <div className="modal-box" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3>{modal.title}</h3>
              <button className="close-btn" onClick={() => setModal(null)}>×</button>
            </div>
            <span className="clause-chip">{modal.clause}</span>
            <p className="modal-p"><b>Claim:</b> “{modal.claim}”</p>
            <p className="modal-p">{modal.issue}</p>
            <div className="legal-box">Legal risk: {modal.legal_risk}</div>
            <button className="btn-secondary" onClick={() => setModal(null)}>Close</button>
          </div>
        </div>
      )}

      {toast && <div className="toast">{toast}</div>}
    </main>
  )
}

function Dropzone({ file, setFile }) {
  const ref = useRef(null)
  const [over, setOver] = useState(false)
  const pick = (f) => f && f.type.startsWith('image/') && setFile(f)
  return (
    <div
      className={'dropzone' + (over ? ' over' : '')}
      onClick={() => ref.current.click()}
      onDragOver={(e) => { e.preventDefault(); setOver(true) }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]) }}
    >
      <div className="drop-icon"><IconUploadCloud /></div>
      <h3>Upload or drop product label/packaging photo</h3>
      <p className={file ? 'loaded' : ''}>{file ? `Image loaded: ${file.name}` : 'Vision model extracts composition and claim text'}</p>
      <input ref={ref} type="file" accept="image/*" hidden onChange={(e) => pick(e.target.files[0])} />
    </div>
  )
}

function Camera({ onCapture }) {
  const video = useRef(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    let stream
    navigator.mediaDevices?.getUserMedia({ video: { facingMode: 'environment' } })
      .then((s) => { stream = s; if (video.current) video.current.srcObject = s })
      .catch(() => setErr('Camera not available. Allow camera permission or use Upload.'))
    return () => stream?.getTracks().forEach((t) => t.stop())
  }, [])
  function snap() {
    const v = video.current
    if (!v?.videoWidth) return
    const c = document.createElement('canvas')
    c.width = v.videoWidth; c.height = v.videoHeight
    c.getContext('2d').drawImage(v, 0, 0)
    c.toBlob((b) => b && onCapture(new File([b], 'camera-capture.jpg', { type: 'image/jpeg' })), 'image/jpeg', 0.9)
  }
  return (
    <div className="camera-container">
      <video ref={video} autoPlay playsInline muted />
      <div className="scanner-laser" />
      <div className="scanner-target" />
      {err && <div className="cam-err">{err}</div>}
      <div className="cam-btn-row"><button className="btn-snap" onClick={snap}>Capture Packaging Frame</button></div>
    </div>
  )
}

function PickupForm({ onDone }) {
  const dates = useRef(nextDates()).current
  const [f, setF] = useState({ date: dates[0], slot: SLOTS[0], name: '', phone: '', address: '' })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  async function submit() {
    setBusy(true); setErr('')
    try { await onDone(f) } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="logistics-box">
      <div className="logistics-title">Schedule zero-landfill pickup &amp; earn <b>+50 Rayeva Eco-Tokens</b></div>
      <div className="form-grid">
        <select value={f.date} onChange={set('date')}>{dates.map((d) => <option key={d}>{d}</option>)}</select>
        <select value={f.slot} onChange={set('slot')}>{SLOTS.map((s) => <option key={s}>{s}</option>)}</select>
        <input className="field" placeholder="Full name" value={f.name} onChange={set('name')} />
        <input className="field" placeholder="Phone number" inputMode="tel" value={f.phone} onChange={set('phone')} />
      </div>
      <textarea className="field" rows={2} placeholder="Pickup address (house, street, city, pincode)" value={f.address} onChange={set('address')} />
      <button className="btn-secondary" disabled={busy || !f.name.trim()} onClick={submit}>
        {busy ? 'Booking...' : 'Confirm Pickup & Claim +50 Tokens'}
      </button>
      {err && <p className="err">{err}</p>}
    </div>
  )
}