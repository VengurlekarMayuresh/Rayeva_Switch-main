// All backend calls live here.
// Defaults directly to the deployed Render backend URL.
const BACKEND_URL = (
  import.meta.env.VITE_API_URL ||
  'https://rayeva-switch.onrender.com'
).replace(/\/+$/, '')

async function request(path, options) {
  const url = `${BACKEND_URL}${path}`
  const res = await fetch(url, options)
  let data = null
  try {
    data = await res.json()
  } catch {
    throw new Error(`Cannot reach backend API at ${url}. Please verify the backend service is running.`)
  }
  if (!res.ok) throw new Error(data?.detail || `Request failed (${res.status})`)
  if (!data) throw new Error('Empty response received from backend API')
  return data
}

const json = (body) => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  scan: ({ file, url, benchmark }) => {
    const fd = new FormData()
    if (file) fd.append('file', file)
    if (url) fd.append('url', url)
    if (benchmark) fd.append('benchmark', benchmark)
    return request('/api/scan', { method: 'POST', body: fd })
  },
  audit: (scan) => request('/api/audit', json({ scan })),
  swap: (scan) => request('/api/swap', json({ scan })),
  wallet: (userId) => request(`/api/wallet/${userId}`),
  pickup: (body) => request('/api/pickups', json(body)),
  certificate: (body) => request('/api/certificates', json(body)),
  getCertificate: (no) => request(`/api/certificates/${no}`),
  health: () => request('/api/health'),
}

// Anonymous user id kept in the browser (replace with your real auth user id when integrating)
export function getUserId() {
  try {
    let id = localStorage.getItem('rayeva_uid')
    if (!id) {
      id = 'u_' + Math.random().toString(36).slice(2, 10)
      localStorage.setItem('rayeva_uid', id)
    }
    return id
  } catch {
    return 'u_guest'
  }
}