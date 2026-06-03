import React, { useState } from 'react'
import { revertirTxn } from '../api'

function fmtARS(n) {
  const v = parseFloat(n || 0)
  const s = Math.abs(v).toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return v < 0 ? `-$${s}` : `+$${s}`
}

function fmtDateTime(iso) {
  return new Date(iso).toLocaleString('es-AR', {
    day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  })
}

function TxnRow({ txn, cuentaById, isReversed, onRefresh }) {
  const [expanded, setExpanded] = useState(false)
  const [loading,  setLoading]  = useState(false)
  const [error,    setError]    = useState('')

  const isReversal = txn.reverses_id != null
  const canRevert  = !isReversal && !isReversed

  const handleRevertir = async () => {
    if (!window.confirm(`¿Revertir la transacción #${txn.id}?\n\n"${txn.description}"\n\nEsto crea una transacción nueva con los asientos opuestos. La original NO se borra.`))
      return
    setLoading(true)
    setError('')
    try {
      await revertirTxn(txn.id)
      onRefresh()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <tr>
        <td style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--muted)' }}>
          #{txn.id}
        </td>
        <td>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <span>{txn.description}</span>
            {isReversal && (
              <span className="txn-badge txn-badge-reversal">
                ↩ reversión de #{txn.reverses_id}
              </span>
            )}
            {isReversed && (
              <span className="txn-badge txn-badge-reversed">revertida</span>
            )}
          </div>
          {error && <div style={{ fontSize: 12, color: 'var(--danger)', marginTop: 4 }}>{error}</div>}
        </td>
        <td style={{ fontSize: 12, color: 'var(--muted)', fontFamily: 'var(--mono)', whiteSpace: 'nowrap' }}>
          {fmtDateTime(txn.created_at)}
        </td>
        <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
          <div style={{ display: 'flex', gap: 6, justifyContent: 'flex-end' }}>
            <button className="btn btn-ghost btn-sm" onClick={() => setExpanded(e => !e)}>
              {expanded ? '▲ ocultar' : '▼ asientos'}
            </button>
            {canRevert && (
              <button className="btn btn-danger btn-sm" onClick={handleRevertir} disabled={loading}>
                {loading ? '...' : '↩ revertir'}
              </button>
            )}
          </div>
        </td>
      </tr>

      {expanded && (
        <tr>
          <td />
          <td colSpan={3} style={{ background: 'var(--surface2)', paddingBottom: 12 }}>
            <table className="tbl" style={{ marginTop: 4 }}>
              <thead>
                <tr>
                  <th>Cuenta</th>
                  <th className="right">Monto</th>
                </tr>
              </thead>
              <tbody>
                {txn.entries.map(e => {
                  const v = parseFloat(e.amount || 0)
                  const cuenta = cuentaById[e.account_id]
                  const cls = v > 0 ? 'amount-positive' : v < 0 ? 'amount-negative' : 'amount-zero'
                  return (
                    <tr key={e.id}>
                      <td>
                        <code style={{ fontSize: 12 }}>
                          {cuenta ? cuenta.code : `id=${e.account_id}`}
                        </code>
                        {cuenta && (
                          <span style={{ color: 'var(--muted)', marginLeft: 6, fontSize: 12 }}>
                            {cuenta.name}
                          </span>
                        )}
                      </td>
                      <td className={`right amount ${cls}`}>{fmtARS(v)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </td>
        </tr>
      )}
    </>
  )
}

export default function TransaccionesList({ transacciones, cuentas, onRefresh }) {
  if (!transacciones.length) return <div className="empty">No hay transacciones registradas.</div>

  const cuentaById = Object.fromEntries(cuentas.map(c => [c.id, c]))
  const reversedIds = new Set(
    transacciones.filter(t => t.reverses_id != null).map(t => t.reverses_id)
  )

  const sorted = [...transacciones].sort((a, b) => b.id - a.id)

  return (
    <div className="card">
      <table className="tbl">
        <thead>
          <tr>
            <th style={{ width: 50 }}>#</th>
            <th>Descripción</th>
            <th>Fecha</th>
            <th style={{ width: 160 }} />
          </tr>
        </thead>
        <tbody>
          {sorted.map(txn => (
            <TxnRow
              key={txn.id}
              txn={txn}
              cuentaById={cuentaById}
              isReversed={reversedIds.has(txn.id)}
              onRefresh={onRefresh}
            />
          ))}
        </tbody>
      </table>
    </div>
  )
}
