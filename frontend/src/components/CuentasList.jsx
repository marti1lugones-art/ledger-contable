import React from 'react'

const TIPO_LABEL = {
  asset: 'Activo', liability: 'Pasivo', equity: 'Patrimonio',
  income: 'Ingreso', expense: 'Gasto',
}
const TIPO_ORDER = ['asset', 'liability', 'equity', 'income', 'expense']

function fmtARS(n) {
  const v = parseFloat(n || 0)
  const abs = Math.abs(v)
  const s = abs.toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return v < 0 ? `-$${s}` : `$${s}`
}

export default function CuentasList({ cuentas }) {
  if (!cuentas.length) return <div className="empty">No hay cuentas registradas.</div>

  const groups = {}
  for (const c of cuentas) {
    if (!groups[c.account_type]) groups[c.account_type] = []
    groups[c.account_type].push(c)
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {TIPO_ORDER.filter(t => groups[t]).map(tipo => (
        <div key={tipo} className="card">
          <div className="card-header">
            <span className="card-title">{TIPO_LABEL[tipo]}s</span>
            <span className={`type-badge type-${tipo}`}>{TIPO_LABEL[tipo]}</span>
          </div>
          <table className="tbl">
            <thead>
              <tr>
                <th>Código</th>
                <th>Nombre</th>
                <th className="right">Saldo</th>
              </tr>
            </thead>
            <tbody>
              {groups[tipo].map(c => {
                const saldo = parseFloat(c.saldo || 0)
                const cls = saldo > 0 ? 'amount-positive' : saldo < 0 ? 'amount-negative' : 'amount-zero'
                return (
                  <tr key={c.id}>
                    <td><code style={{ fontSize: 13 }}>{c.code}</code></td>
                    <td style={{ color: 'var(--muted)' }}>{c.name}</td>
                    <td className={`right amount ${cls}`}>{fmtARS(saldo)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      ))}
    </div>
  )
}
