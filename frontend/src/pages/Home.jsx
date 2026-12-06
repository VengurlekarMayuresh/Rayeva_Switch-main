import { Link } from 'react-router-dom'

const FEATURES = [
  ['01', 'Visual Packaging Scan', 'Upload a photo or paste a product link. Material composition and eco-claims are extracted automatically.'],
  ['02', 'ISO 14021 Greenwash Audit', 'Claims are checked against the standard to flag misleading declarations.'],
  ['03', 'Certified Rayeva Swap', 'Get a verified zero-waste alternative from the Rayeva catalog with plastic and CO₂ savings.'],
  ['04', 'Closed-Loop Pickup', 'Book doorstep pickup for old plastic packaging. Zero landfill.'],
  ['05', 'Eco-Rewards & ESG Certificate', 'Earn Eco-Tokens and a verifiable digital impact certificate.'],
]

export default function Home() {
  return (
    <main className="wrap">
      <header className="home-nav">
        <div className="brand-mini">
          <img src="/logo.svg" alt="" width="34" height="34" />
          <strong>Rayeva</strong>
        </div>
        <Link to="/circularity" className="btn-feature">Feature →</Link>
      </header>

      <section className="hero">
        <h1>Conscious consumption, <span className="grad">all the way to recycling.</span></h1>
        <p className="subhead">
          Scan any product, expose greenwashing, swap to a verified Rayeva alternative, and recycle the old one from your doorstep.
        </p>
        <Link to="/circularity" className="btn-primary hero-btn">Try Circularity AI</Link>
      </section>

      <section className="feature-grid">
        {FEATURES.map(([n, t, d]) => (
          <div key={n} className="feature-tile">
            <span className="pipe-num">{n}</span>
            <h3>{t}</h3>
            <p>{d}</p>
          </div>
        ))}
      </section>
    </main>
  )
}
