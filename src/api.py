"""
api.py — API REST del ledger contable (Fase 2).

Endpoints:
  POST /cuentas                       crear cuenta
  GET  /cuentas                       listar cuentas con saldo
  GET  /cuentas/{id}                  detalle de una cuenta
  POST /transacciones                 registrar transacción (valida suma-cero)
  GET  /transacciones                 listar transacciones con asientos
  GET  /cuentas/{id}/movimientos      extracto de movimientos de una cuenta

Atomicidad: cada request vive en su propia sesión DB. El get_db()
hace commit al terminar o rollback ante cualquier excepción (incluyendo
HTTPException). O todo entra, o nada entra.

Arrancar:
    uvicorn src.api:app --reload --port 8000
"""

import sys
from decimal import Decimal
from pathlib import Path
from typing import Generator

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker, selectinload

sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv()

from ledger import (
    InsufficientFundsError,
    TransactionImbalanceError,
    create_account,
    engine,
    get_audit_log,
    get_balance,
    init_db,
    record_transaction,
    reverse_transaction,
)
from modelos import Account, AuditEventType, Entry, Transaction
from schemas import (
    AuditLogResponse,
    CuentaCreate,
    CuentaResponse,
    MovimientoResponse,
    TransaccionCreate,
    TransaccionResponse,
)

# ── App ────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Ledger Contable",
    description="API de contabilidad de doble entrada.",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # restringir en producción
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Base de datos ─────────────────────────────────────────────────────────────

_DBSession = sessionmaker(bind=engine, expire_on_commit=False)


@app.on_event("startup")
def on_startup() -> None:
    """Crea las tablas al arrancar si no existen (idempotente)."""
    init_db()


def get_db() -> Generator[Session, None, None]:
    """
    Dependency de FastAPI: provee una sesión DB por request.

    Flujo:
      - El endpoint recibe la sesión via Depends(get_db).
      - Si todo termina bien → commit().
      - Si se lanza cualquier excepción (incluyendo HTTPException) → rollback().
      - La sesión siempre se cierra al salir.

    Esto garantiza atomicidad: o el request completo se aplica, o nada.
    """
    db = _DBSession()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# ── Helpers internos ──────────────────────────────────────────────────────────

def _get_account_or_404(db: Session, account_id: int) -> Account:
    """Devuelve la cuenta o lanza HTTPException 404."""
    account = db.get(Account, account_id)
    if account is None:
        raise HTTPException(
            status_code=404,
            detail=f"No existe la cuenta con id={account_id}.",
        )
    return account


def _build_cuenta_response(db: Session, account: Account) -> CuentaResponse:
    """Construye CuentaResponse calculando el saldo en el momento."""
    return CuentaResponse(
        id=account.id,
        code=account.code,
        name=account.name,
        account_type=account.account_type,
        saldo=get_balance(db, account.id),
        created_at=account.created_at,
    )


# ── Endpoints: cuentas ────────────────────────────────────────────────────────

@app.post(
    "/cuentas",
    status_code=201,
    response_model=CuentaResponse,
    summary="Crear una cuenta contable",
)
def crear_cuenta(body: CuentaCreate, db: Session = Depends(get_db)):
    """
    Crea una cuenta contable.
    - **409** si ya existe una cuenta con el mismo `code`.
    """
    try:
        account = create_account(db, body.code, body.name, body.account_type)
        db.flush()
        return _build_cuenta_response(db, account)
    except ValueError as exc:
        msg = str(exc)
        raise HTTPException(
            status_code=409 if "Ya existe" in msg else 422,
            detail=msg,
        )


@app.get(
    "/cuentas",
    response_model=list[CuentaResponse],
    summary="Listar cuentas con sus saldos",
)
def listar_cuentas(db: Session = Depends(get_db)):
    """Devuelve todas las cuentas con su saldo actual."""
    accounts = db.execute(select(Account).order_by(Account.code)).scalars().all()
    return [_build_cuenta_response(db, a) for a in accounts]


@app.get(
    "/cuentas/{account_id}",
    response_model=CuentaResponse,
    summary="Detalle de una cuenta",
)
def obtener_cuenta(account_id: int, db: Session = Depends(get_db)):
    """
    Devuelve el detalle de una cuenta con su saldo actual.
    - **404** si no existe la cuenta.
    """
    account = _get_account_or_404(db, account_id)
    return _build_cuenta_response(db, account)


# ── Endpoints: transacciones ──────────────────────────────────────────────────

@app.post(
    "/transacciones",
    status_code=201,
    response_model=TransaccionResponse,
    summary="Registrar una transacción",
)
def crear_transaccion(
    body:            TransaccionCreate,
    validar_fondos:  bool = False,
    db:              Session = Depends(get_db),
):
    """
    Registra una transacción con sus asientos.

    La **regla de oro** se valida antes de tocar la base de datos:
    la suma de todos los `amount` debe ser exactamente **0**.

    - **422** si los asientos no suman cero (con detalle de la diferencia).
    - **422** si algún `account_id` no existe.
    - **422** si hay menos de 2 asientos.
    - **422** (InsufficientFunds) si `validar_fondos=true` y alguna cuenta
      quedaría con saldo negativo (bloqueo SELECT FOR UPDATE aplicado).
    """
    entries_raw = [
        {"account_id": e.account_id, "amount": e.amount}
        for e in body.entries
    ]
    try:
        txn = record_transaction(
            db, body.description, entries_raw,
            validar_fondos=validar_fondos,
        )
        db.flush()
        db.refresh(txn)
        return txn
    except InsufficientFundsError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except TransactionImbalanceError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.get(
    "/transacciones",
    response_model=list[TransaccionResponse],
    summary="Listar transacciones",
)
def listar_transacciones(db: Session = Depends(get_db)):
    """
    Devuelve todas las transacciones con sus asientos.
    Usa carga eager para evitar N+1 queries.
    """
    txns = db.execute(
        select(Transaction)
        .options(selectinload(Transaction.entries))
        .order_by(Transaction.created_at)
    ).scalars().all()
    return txns


# ── Endpoint: movimientos de una cuenta ──────────────────────────────────────

@app.get(
    "/cuentas/{account_id}/movimientos",
    response_model=list[MovimientoResponse],
    summary="Extracto de movimientos de una cuenta",
)
def obtener_movimientos(account_id: int, db: Session = Depends(get_db)):
    """
    Devuelve el historial de asientos de una cuenta (su extracto bancario),
    ordenado del más antiguo al más reciente.
    - **404** si no existe la cuenta.
    """
    _get_account_or_404(db, account_id)

    rows = db.execute(
        select(Entry, Transaction.description)
        .join(Transaction, Entry.transaction_id == Transaction.id)
        .where(Entry.account_id == account_id)
        .order_by(Entry.created_at)
    ).all()

    return [
        MovimientoResponse(
            entry_id=entry.id,
            transaction_id=entry.transaction_id,
            descripcion_transaccion=description,
            amount=Decimal(str(entry.amount)),
            created_at=entry.created_at,
        )
        for entry, description in rows
    ]


# ── Endpoints Fase 4: reversión y auditoría ───────────────────────────────────

@app.post(
    "/transacciones/{transaction_id}/revertir",
    status_code=201,
    response_model=TransaccionResponse,
    summary="Revertir una transacción",
)
def revertir_transaccion(transaction_id: int, db: Session = Depends(get_db)):
    """
    Crea una transacción de reversión que anula la original.

    La transacción original **no se borra ni se modifica** (inmutabilidad).
    La reversión tiene los mismos asientos con montos negados y su campo
    `reverses_id` apunta a la original.

    - **404** si la transacción no existe.
    - **409** si la transacción ya fue revertida anteriormente.
    """
    try:
        reversal = reverse_transaction(db, transaction_id)
        db.flush()
        db.refresh(reversal)
        return reversal
    except ValueError as exc:
        msg = str(exc)
        status = 409 if "ya fue revertida" in msg else 404
        raise HTTPException(status_code=status, detail=msg)


@app.get(
    "/auditoria",
    response_model=list[AuditLogResponse],
    summary="Consultar el log de auditoría",
)
def consultar_auditoria(
    transaction_id: int | None = None,
    evento:         AuditEventType | None = None,
    limit:          int = 200,
    db:             Session = Depends(get_db),
):
    """
    Devuelve el log de auditoría, ordenado por fecha ascendente.

    Filtros opcionales:
    - `transaction_id`: ver solo los eventos de una transacción específica.
    - `evento`: `transaccion_creada` o `transaccion_revertida`.
    - `limit`: máximo de registros (default 200).
    """
    return get_audit_log(db, transaction_id=transaction_id, evento=evento, limit=limit)
