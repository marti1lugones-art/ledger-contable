import React from 'react'

const EVENTO_LABEL = {
  transaccion_creada:    'Transacción creada',
  transaccion_revertida: 'Transacción revertida',
}

function fmtDateTime(iso) {
  return new Date(iso).toLocaleString('es-AR', {
    day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
  })
}

export default function AuditoriaLog({ auditoria }) {
  if (!auditoria.length) return <div className="empty">El log de auditoría está vacío.</div>

  const sorted = [...auditoria].sort((a, b) => b.id - a.id)

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Log de auditoría</span>
        <span style={{ fontSize: 12, color: 'var(--muted)' }}>{auditoria.length} eventos</span>
      </div>
      <div className="card-body" style={{ padding: '0 18px' }}>
        <div className="audit-timeline">
          {sorted.map(entry => {
            const isReversed = entry.evento === 'transaccion_revertida'
            return (
              <div key={entry.id} className="audit-item">
                <div className={`audit-dot ${isReversed ? 'audit-dot-reversed' : 'audit-dot-created'}`} />
                <div className="audit-body">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                    <span className="audit-evento">
                      {EVENTO_LABEL[entry.evento] || entry.evento}
                    </span>
                    <span style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--muted)' }}>
                      txn #{entry.transaction_id}
                    </span>
                  </div>
                  <div className="audit-detalle">{entry.detalle}</div>
                </div>
                <div className="audit-time">{fmtDateTime(entry.created_at)}</div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
