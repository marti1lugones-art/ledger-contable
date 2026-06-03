import React, { useState } from 'react'
import { crearTransaccion } from '../api'

const EMPTY_ENTRY = () => ({ account_id: '', amount: '' })

export default function NuevaTransaccion({ cuentas, onSuccess }) {
  const [description, setDescription] = useState('')
  const [entries,     setEntries]     = useState([EMPTY_ENTRY(), EMPTY_ENTRY()])
  const [error,       setError]       = useState('')
  const [success,     setSuccess]     = useState('')
  const [loading,     setLoading]     = useState(false)

  // Suma en vivo (usando parseFloat — seguro para UI)
  const total = entries.reduce((s, e) => s + (parseFloat(e.amount) || 0), 0)
  const isBalanced  = Math.abs(total) < 0.001
  const allFilled   = entries.every(e => e.account_id && e.amount !== '')
  const canSubmit   = description.trim() && allFilled && isBalanced && !loading

  const updateEntry = (i, field, value) =>
    setEntries(prev => prev.map((e, idx) => idx === i ? { ...e, [field]: value } : e))

  const addEntry    = () => setEntries(prev => [...prev, EMPTY_ENTRY()])
  const removeEntry = (i) => setEntries(prev => prev.filter((_, idx) => idx !== i))

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError(''); setSuccess(''); setLoading(true)
    try {
      await crearTransaccion({
        description: description.trim(),
        entries: entries.map(e => ({
          account_id: parseInt(e.account_id),
          amount:     e.amount,
        })),
      })
      setSuccess('✅ Transacción registrada correctamente.')
      setDescription('')
      setEntries([EMPTY_ENTRY(), EMPTY_ENTRY()])
      onSuccess()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const fmtTotal = Math.abs(total).toLocaleString('es-AR', {
    minimumFractionDigits: 2, maximumFractionDigits: 2,
  })

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Nueva Transacción</span>
      </div>
      <div className="card-body">
        <form onSubmit={handleSubmit}>

          {/* Descripción */}
          <div className="form-group">
            <label className="form-label">Descripción</label>
            <input
              className="form-input"
              value={description}
              onChange={e => setDescription(e.target.value)}
              placeholder="Ej: Pago de alquiler mensual"
              disabled={loading}
            />
          </div>

          {/* Asientos */}
          <div className="form-group">
            <label className="form-label">Asientos</label>

            {entries.map((entry, i) => (
              <div key={i} className="entry-row">
                <select
                  className="form-input form-select"
                  style={{ flex: 2 }}
                  value={entry.account_id}
                  onChange={e => updateEntry(i, 'account_id', e.target.value)}
                  disabled={loading}
                >
                  <option value="">— Seleccionar cuenta —</option>
                  {cuentas.map(c => (
                    <option key={c.id} value={c.id}>
                      {c.code} — {c.name}
                    </option>
                  ))}
                </select>

                <input
                  className="form-input"
                  style={{ flex: 1, fontFamily: 'var(--mono)', textAlign: 'right' }}
                  type="number"
                  step="0.01"
                  placeholder="0.00"
                  value={entry.amount}
                  onChange={e => updateEntry(i, 'amount', e.target.value)}
                  disabled={loading}
                />

                {entries.length > 2 && (
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => removeEntry(i)}
                    disabled={loading}
                    title="Quitar asiento"
                  >
                    ✕
                  </button>
                )}
              </div>
            ))}

            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={addEntry}
              disabled={loading}
              style={{ marginTop: 6, alignSelf: 'flex-start' }}
            >
              + Agregar asiento
            </button>
          </div>

          {/* Suma en vivo */}
          <div className={`sum-indicator ${isBalanced ? 'sum-ok' : 'sum-err'}`}>
            <span>{isBalanced ? '✅' : '⚠'}</span>
            <span>
              {isBalanced
                ? 'Balancea — la transacción está lista para enviarse.'
                : <>No balancea — diferencia: <span className="sum-val">${fmtTotal}</span></>
              }
            </span>
          </div>

          {/* Mensajes */}
          {error   && <div className="msg-error"   style={{ marginBottom: 12 }}>{error}</div>}
          {success && <div className="msg-success" style={{ marginBottom: 12 }}>{success}</div>}

          <button
            type="submit"
            className="btn btn-primary"
            disabled={!canSubmit}
          >
            {loading
              ? <><span className="spinner" />Registrando...</>
              : 'Registrar Transacción'
            }
          </button>

        </form>
      </div>
    </div>
  )
}
