"""
ledger.py — Núcleo contable: doble entrada, validaciones y saldos.

Funciones públicas:
  init_db()            → crea las tablas si no existen
  get_session()        → contexto de sesión SQLAlchemy
  create_account(...)  → crea una cuenta contable
  record_transaction(...)→ valida y registra una transacción
  get_balance(...)     → saldo actual de una cuenta

Invariante central:
  record_transaction rechaza con TransactionImbalanceError si
  sum(entry.amount) ≠ 0. Esta comprobación ocurre ANTES de tocar
  la base de datos: o todo entra, o nada entra.

Sobre la migración a PostgreSQL (Fase 3):
  Solo hay que cambiar DATABASE_URL. El resto del código es idéntico.
  SQLAlchemy abstrae el motor; los bloqueos FOR UPDATE se agregan en Fase 3.
"""

from contextlib import contextmanager
from decimal import Decimal
from typing import Generator

from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session, sessionmaker

from modelos import Account, AccountType, Base, Entry, Transaction

# ── Configuración de la base de datos ────────────────────────────────────────
# Fase 1: SQLite local.
# Fase 3: cambiar por "postgresql+psycopg2://user:pass@host/db"
DATABASE_URL = "sqlite:///ledger.db"

engine       = create_engine(DATABASE_URL, echo=False)
_SessionFactory = sessionmaker(bind=engine, expire_on_commit=False)

ZERO = Decimal("0")


# ── Error específico del ledger ───────────────────────────────────────────────

class TransactionImbalanceError(ValueError):
    """
    Excepción lanzada cuando los asientos de una transacción no suman cero.
    Mensaje incluye la suma actual para facilitar el diagnóstico.
    """
    pass


# ── Setup ─────────────────────────────────────────────────────────────────────

def init_db() -> None:
    """Crea todas las tablas en la base de datos (idempotente)."""
    Base.metadata.create_all(engine)


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """
    Context manager que abre una sesión y la confirma (commit) al salir,
    o hace rollback si ocurre una excepción.

    Uso:
        with get_session() as session:
            account = create_account(session, "CAJA", "Caja", AccountType.ASSET)
    """
    session = _SessionFactory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# ── Operaciones del ledger ────────────────────────────────────────────────────

def create_account(
    session:      Session,
    code:         str,
    name:         str,
    account_type: AccountType,
) -> Account:
    """
    Crea una cuenta contable.

    Raises:
        ValueError: si ya existe una cuenta con ese código.
    """
    existing = session.execute(
        select(Account).where(Account.code == code)
    ).scalar_one_or_none()

    if existing is not None:
        raise ValueError(f"Ya existe una cuenta con el código '{code}'.")

    account = Account(code=code, name=name, account_type=account_type)
    session.add(account)
    session.flush()   # asigna el id sin hacer commit
    return account


def record_transaction(
    session:     Session,
    description: str,
    entries:     list[dict],
) -> Transaction:
    """
    Valida y registra una transacción con sus asientos.

    Parámetros:
        entries: lista de dicts {"account_id": int, "amount": Decimal | str | int}
                 El amount puede ser positivo o negativo.

    La regla de oro: sum(entry["amount"]) DEBE ser exactamente 0.
    Si no cuadra, lanza TransactionImbalanceError ANTES de tocar la DB.

    Raises:
        ValueError:                 si hay menos de 2 asientos o montos inválidos.
        TransactionImbalanceError:  si los asientos no suman cero.
        ValueError:                 si algún account_id no existe.
    """
    # ── Mínimo de asientos ────────────────────────────────────────────────────
    if len(entries) < 2:
        raise ValueError(
            f"Una transacción requiere al menos 2 asientos; "
            f"se recibieron {len(entries)}."
        )

    # ── Convertir a Decimal y validar ─────────────────────────────────────────
    amounts: list[Decimal] = []
    for i, e in enumerate(entries):
        try:
            amount = Decimal(str(e["amount"]))
        except Exception as exc:
            raise ValueError(
                f"Monto inválido en el asiento {i}: {e.get('amount')!r} → {exc}"
            )
        amounts.append(amount)

    total = sum(amounts)
    if total != ZERO:
        detail = " | ".join(
            f"cuenta {e['account_id']}: {a:+.2f}"
            for e, a in zip(entries, amounts)
        )
        raise TransactionImbalanceError(
            f"La transacción no cuadra: la suma de los asientos es {total:+.2f} "
            f"(debe ser exactamente 0).\n"
            f"  Detalle: {detail}\n"
            f"  Diferencia: {total:+.2f}"
        )

    # ── Verificar que todas las cuentas existen ───────────────────────────────
    for e in entries:
        account_id = e.get("account_id")
        if session.get(Account, account_id) is None:
            raise ValueError(f"No existe la cuenta con id={account_id}.")

    # ── Insertar transaction + entries atómicamente ───────────────────────────
    txn = Transaction(description=description)
    session.add(txn)
    session.flush()   # obtener txn.id

    for e, amount in zip(entries, amounts):
        session.add(Entry(
            transaction_id = txn.id,
            account_id     = e["account_id"],
            amount         = amount,
        ))

    return txn


def get_balance(session: Session, account_id: int) -> Decimal:
    """
    Calcula el saldo actual de una cuenta.
    Saldo = suma de todos los entry.amount de esa cuenta.
    Devuelve Decimal("0") si la cuenta no tiene asientos.
    """
    result = session.execute(
        select(func.sum(Entry.amount)).where(Entry.account_id == account_id)
    ).scalar()

    return Decimal(str(result)) if result is not None else ZERO
