const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const get = async (path) => {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return res.json()
}

const post = async (path, body = null) => {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : null,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = typeof data?.detail === 'string'
      ? data.detail
      : JSON.stringify(data?.detail || data)
    throw new Error(detail || `Error HTTP ${res.status}`)
  }
  return data
}

export const getCuentas       = ()      => get('/cuentas')
export const getTransacciones = ()      => get('/transacciones')
export const getAuditoria     = ()      => get('/auditoria')
export const crearTransaccion = (body)  => post('/transacciones', body)
export const revertirTxn      = (id)    => post(`/transacciones/${id}/revertir`)
