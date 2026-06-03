import React from 'react'

const TIPOS = [
  { key: 'asset',     label: 'Activos'     },
  { key: 'liability', label: 'Pasivos'     },
  { key: 'equity',    label: 'Patrimonio'  },
  { key: 'income',    label: 'Ingresos'    },
  { key: 'expense',   label: 'Gastos'      },
]

function fmtARS(n) {
  const abs = Math.abs(n)
  const formatted = abs.toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return n < 0 ? `-$${formatted}` : `$${formatted}`
}

export default function BalanceGeneral({ cuentas }) {
  if (!cuentas.length) return null

  const total = cuentas.reduce((s, c) => s + parseFloat(c.saldo || 0), 0)
  const isBalanced = Math.abs(total) < 0.01

  const byTipo = {}
  for (const c of cuentas) {
    byTipo[c.account_type] = (byTipo[c.account_type] || 0) + parseFloat(c.saldo || 0)
  }

  return (
    <div className={`balance-hero ${isBalanced ? 'balanced' : 'unbalanced'}`}>
      <div className="balance-status">
        <span className="balance-icon">{isBalanced ? '✅' : '❌'}</span>
        <div>
          <div className="balance-label">
            {isBalanced ? 'SISTEMA BALANCEADO' : 'SISTEMA DESBALANCEADO'}
          </div>
          <div className="balance-sum" style={{ color: isBalanced ? 'var(--success)' : 'var(--danger)' }}>
            Suma de todos los saldos: {fmtARS(total)}
          </div>
        </div>
      </div>

      <div className="balance-breakdown">
        {TIPOS.map(({ key, label }) =>
          byTipo[key] !== undefined ? (
            <div key={key} className="balance-item">
              <div className="balance-item-label">{label}</div>
              <div className={`balance-item-value amount ${byTipo[key] > 0 ? 'amount-positive' : byTipo[key] < 0 ? 'amount-negative' : 'amount-zero'}`}>
                {fmtARS(byTipo[key])}
              </div>
            </div>
          ) : null
        )}
      </div>
    </div>
  )
}
