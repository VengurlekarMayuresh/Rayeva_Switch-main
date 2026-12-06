import { Routes, Route } from 'react-router-dom'
import Home from './pages/Home.jsx'
import Circularity from './pages/Circularity.jsx'
import Certificate from './pages/Certificate.jsx'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/circularity" element={<Circularity />} />
      <Route path="/certificate/:certNo" element={<Certificate />} />
      <Route path="*" element={<Home />} />
    </Routes>
  )
}
