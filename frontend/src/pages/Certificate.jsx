import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api.js'

export default function Certificate() {
  const { certNo } = useParams()
  const [c, setC] = useState(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    api.getCertificate(certNo).then(setC).catch((e) => setErr(e.message))
  }, [certNo])

  if (err) return <main className="wrap"><p className="err">{err}</p><Link to="/">Home</Link></main>
  if (!c) return <main className="wrap"><p className="muted-note">Loading certificate...</p></main>

  return (
    <main className="wrap cert-page">
      <div className="cert-card big">
        <div className="cert-header">
          <div>
            <img src="/logo.svg" alt="" width="40" height="40" />
            <h2>Circularity Impact Attestation</h2>
            <span className="cert-id">{c.cert_no} · Issued {new Date(c.issued_at).toLocaleDateString('en-IN', { dateStyle: 'long' })}</span>
          </div>
          <span className="cert-badge">VERIFIED BY RAYEVA</span>
        </div>
        <div className="impact-grid">
          <div className="impact-item"><span className="impact-val">{c.plastic_saved_kg} kg</span><span className="impact-sub">Plastic diverted / year</span></div>
          <div className="impact-item"><span className="impact-val">{c.co2_saved_kg} kg</span><span className="impact-sub">CO₂ reduced / year</span></div>
        </div>
        <table className="cert-table">
          <tbody>
            <tr><td>Product replaced</td><td>{c.replaced_product}</td></tr>
            <tr><td>Certified replacement</td><td>{c.replacement_product}</td></tr>
            <tr><td>Greenwash score of old product</td><td>{c.greenwash_score}/100 ({c.violations} violation{c.violations === 1 ? '' : 's'})</td></tr>
            <tr><td>Recycling pickup ID</td><td>{c.tracking_id}</td></tr>
          </tbody>
        </table>
        <p className="muted-note">{c.note}</p>
        <div className="no-print row-gap">
          <button className="btn-primary" onClick={() => window.print()}>Print / Save as PDF</button>
          <Link className="btn-secondary center" to="/circularity">Back to Circularity AI</Link>
        </div>
      </div>
    </main>
  )
}
