"""
schemas.py — Modelos Pydantic para request/response de la API.

Separamos intencionalmente los schemas de los modelos SQLAlchemy (modelos.py):
  - Los modelos SQLAlchemy representan la tabla en la DB.
  - Los schemas Pydantic validan y serializan lo que entra y sale de la API.

Sobre Decimal:
  Usamos Decimal en todos los montos. Pydantic v2 acepta strings, ints y floats
  al parsear y devuelve Decimal internamente. En JSON, serializa como número
  (ej: 10000.0). Para mostrar decimales exactos se puede configurar serialización
  a string; en este MVP dejamos el comportamiento por defecto.
"""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_validator

from modelos import AccountType, AuditEventType


# ── Request bodies ────────────────────────────────────────────────────────────

class EntryCreate(BaseModel):
    """Un asiento dentro de una transacción."""
    account_id: int
    amount: Decimal   # positivo = entra a la cuenta, negativo = sale

    @field_validator("amount")
    @classmethod
    def amount_no_cero(cls, v: Decimal) -> Decimal:
        if v == Decimal("0"):
            raise ValueError("El monto de un asiento no puede ser cero.")
        return v


class TransaccionCreate(BaseModel):
    """Solicitud de registro de una transacción con sus asientos."""
    description: str
    entries: list[EntryCreate]

    @field_validator("entries")
    @classmethod
    def minimo_dos_asientos(cls, v: list) -> list:
        if len(v) < 2:
            raise ValueError(
                f"Una transacción requiere al menos 2 asientos; "
                f"se recibieron {len(v)}."
            )
        return v


class CuentaCreate(BaseModel):
    """Solicitud de creación de una cuenta contable."""
    code:         str
    name:         str
    account_type: AccountType


# ── Responses ─────────────────────────────────────────────────────────────────

class EntryResponse(BaseModel):
    """Asiento devuelto en la respuesta."""
    model_config = ConfigDict(from_attributes=True)

    id:             int
    transaction_id: int
    account_id:     int
    amount:         Decimal
    created_at:     datetime


class TransaccionResponse(BaseModel):
    """Transacción con todos sus asientos."""
    model_config = ConfigDict(from_attributes=True)

    id:          int
    description: str
    entries:     list[EntryResponse]
    reverses_id: int | None   # Fase 4: NULL = normal; int = es reversión de esa txn
    created_at:  datetime


class AuditLogResponse(BaseModel):
    """Entrada del log de auditoría."""
    model_config = ConfigDict(from_attributes=True)

    id:             int
    evento:         AuditEventType
    transaction_id: int | None
    detalle:        str
    created_at:     datetime


class CuentaResponse(BaseModel):
    """Cuenta con su saldo calculado."""
    id:           int
    code:         str
    name:         str
    account_type: AccountType
    saldo:        Decimal
    created_at:   datetime


class MovimientoResponse(BaseModel):
    """
    Un movimiento en el extracto de una cuenta.
    Combina datos del Entry y de su Transaction.
    """
    entry_id:                int
    transaction_id:          int
    descripcion_transaccion: str
    amount:                  Decimal
    created_at:              datetime
