import React, { useState, useEffect, useCallback } from 'react'
import { getCuentas, getTransacciones, getAuditoria } from './api'
import BalanceGeneral     from './components/BalanceGeneral'
import CuentasList        from './components/CuentasList'
import TransaccionesList  from './components/TransaccionesList'
import NuevaTransaccion   from './components/NuevaTransaccion'
import AuditoriaLog       from './components/AuditoriaLog'

const TABS = [
  { id: 'cuentas',       label: '📊 Cuentas'        },
  { id: 'transacciones', label: '📋 Transacciones'   },
  { id: 'nueva',         label: '✏️  Nueva Transacción' },
  { id: 'auditoria',     label: '🔍 Auditoría'       },
]

export default function App() {
  const [tab,           setTab]           = useState('cuentas')
  const [cuentas,       setCuentas]       = useState([])
  const [transacciones, setTransacciones] = useState([])
  const [auditoria,     setAuditoria]     = useState([])
  const [loading,       setLoading]       = useState(false)
  const [error,         setError]         = useState('')
  const [lastUpdate,    setLastUpdate]    = useState(null)

  const refresh = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [c, t, a] = await Promise.all([
        getCuentas(), getTransacciones(), getAuditoria(),
      ])
      setCuentas(c)
      setTransacciones(t)
      setAuditoria(a)
      setLastUpdate(new Date())
    } catch (e) {
      setError(`No se pudo conectar con la API: ${e.message}`)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { refresh() }, [refresh])

  const fmtTime = (d) => d
    ? d.toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    : '—'

  return (
    <div className="app">

      {/* ── Header ──────────────────────────────────────────── */}
      <header className="header">
        <div className="header-brand">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
            <polyline points="14 2 14 8 20 8"/>
            <line x1="16" y1="13" x2="8" y2="13"/>
            <line x1="16" y1="17" x2="8" y2="17"/>
          </svg>
          Ledger Contable
        </div>
        <div className="header-meta">
          {error && <span style={{ color: 'var(--danger)' }}>⚠ {error}</span>}
          {lastUpdate && <span>Actualizado: {fmtTime(lastUpdate)}</span>}
          <button
            className="btn btn-ghost btn-sm"
            onClick={refresh}
            disabled={loading}
            style={{ display: 'flex', alignItems: 'center', gap: 5 }}
          >
            {loading ? <span className="spinner" /> : '↺'}
            Actualizar
          </button>
        </div>
      </header>

      {/* ── Main content ─────────────────────────────────────── */}
      <main className="main">

        {/* Balance general — siempre visible */}
        <BalanceGeneral cuentas={cuentas} />

        {/* Tabs */}
        <div>
          <div className="tabs">
            {TABS.map(t => (
              <button
                key={t.id}
                className={`tab ${tab === t.id ? 'active' : ''}`}
                onClick={() => setTab(t.id)}
              >
                {t.label}
              </button>
            ))}
          </div>

          {tab === 'cuentas' && (
            <CuentasList cuentas={cuentas} />
          )}

          {tab === 'transacciones' && (
            <TransaccionesList
              transacciones={transacciones}
              cuentas={cuentas}
              onRefresh={refresh}
            />
          )}

          {tab === 'nueva' && (
            <NuevaTransaccion
              cuentas={cuentas}
              onSuccess={() => { refresh(); setTab('transacciones') }}
            />
          )}

          {tab === 'auditoria' && (
            <AuditoriaLog auditoria={auditoria} />
          )}
        </div>

      </main>
    </div>
  )
}
