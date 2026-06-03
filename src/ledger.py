"""
ledger.py — Núcleo contable: doble entrada, validaciones y saldos.

Fase 3 — tres adiciones sobre Fase 2:

  1. DATABASE_URL desde variable de entorno (.env).
     Fase 1-2: "sqlite:///ledger.db"
     Fase 3+:  "postgresql://localhost/ledger"
     Cambiar la URL es el único cambio de configuración necesario.

  2. SELECT FOR UPDATE — bloqueos a nivel de fila en PostgreSQL.
     Cuando se registra una transacción, se bloquean todas las filas
     de Account involucradas antes de leer saldos o insertar entries.
     Las cuentas se bloquean en ORDEN ASCENDENTE DE ID para evitar
     deadlocks: si dos transacciones compiten por las mismas cuentas,
     la que llegue primero bloquea y la otra espera; nunca se trabarán
     mutuamente porque ambas piden los bloqueos en el mismo orden.

  3. validar_fondos — verificación anti-sobregiro.
     Cuando es True, record_transaction verifica (con los datos ya
     bloqueados) que ninguna cuenta quede con saldo negativo después
     de aplicar los asientos. Si alguna quedaría negativa, lanza
     InsufficientFundsError antes de tocar la DB.
"""

import os
from contextlib import contextmanager
from decimal import Decimal
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session, sessionmaker

from modelos import Account, AccountType, AuditEventType, AuditLog, Base, Entry, Transaction

load_dotenv()

# ── Configuración de la base de datos ────────────────────────────────────────
# Fase 3: leído de .env para poder cambiar entre SQLite (dev) y PostgreSQL.
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://localhost/ledger")

engine = create_engine(
    DATABASE_URL,
    echo=False,
    # Pool sizing para el test de concurrencia (100 hilos simultáneos):
    # pool_size=20 conexiones permanentes + max_overflow=30 bajo demanda = 50 total.
    # SQLite ignora estos parámetros; PostgreSQL los usa.
    pool_size=20,
    max_overflow=30,
    pool_pre_ping=True,   # verifica la conexión antes de usarla
)
_SessionFactory = sessionmaker(bind=engine, expire_on_commit=False)

ZERO = Decimal("0")


# ── Errores específicos del ledger ────────────────────────────────────────────

class TransactionImbalanceError(ValueError):
    """Los asientos de la transacción no suman cero."""
    pass


class InsufficientFundsError(ValueError):
    """
    Un asiento de débito dejaría una cuenta con saldo negativo.
    Solo se lanza cuando record_transaction se llama con validar_fondos=True.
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
    session.flush()
    return account


def record_transaction(
    session:         Session,
    description:     str,
    entries:         list[dict],
    validar_fondos:  bool = False,
) -> Transaction:
    """
    Valida y registra una transacción con sus asientos.

    Parámetros:
        entries:        lista de dicts {"account_id": int, "amount": Decimal | str | int}
        validar_fondos: si True, verifica que ninguna cuenta quede negativa.
                        Requiere SELECT FOR UPDATE (PostgreSQL).

    Raises:
        ValueError:                si hay < 2 asientos o montos inválidos.
        TransactionImbalanceError: si los asientos no suman cero.
        ValueError:                si algún account_id no existe.
        InsufficientFundsError:    si validar_fondos=True y alguna cuenta
                                   quedaría con saldo negativo.
    """
    # ── 1. Mínimo de asientos ─────────────────────────────────────────────────
    if len(entries) < 2:
        raise ValueError(
            f"Una transacción requiere al menos 2 asientos; "
            f"se recibieron {len(entries)}."
        )

    # ── 2. Convertir a Decimal y validar suma-cero ───────────────────────────
    amounts: list[Decimal] = []
    for i, e in enumerate(entries):
        try:
            amount = Decimal(str(e["amount"]))
        except Exception as exc:
            raise ValueError(
                f"Monto inválido en asiento {i}: {e.get('amount')!r} → {exc}"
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

    # ── 3. SELECT FOR UPDATE — bloquear cuentas ───────────────────────────────
    # Bloqueamos todas las filas de Account involucradas ANTES de leer saldos
    # o insertar entries. Esto serializa las transacciones concurrentes sobre
    # las mismas cuentas.
    #
    # ORDEN ASCENDENTE DE ID — prevención de deadlocks:
    # Si la transacción A bloquea cuenta 1 luego 2, y la transacción B bloquea
    # cuenta 2 luego 1, pueden trabarse mutuamente. Al bloquear siempre en el
    # mismo orden, la segunda transacción simplemente espera a la primera.
    account_ids_unicos = sorted({int(e["account_id"]) for e in entries})

    cuentas_bloqueadas: dict[int, Account] = {}
    for aid in account_ids_unicos:
        cuenta = session.execute(
            select(Account).where(Account.id == aid).with_for_update()
        ).scalar_one_or_none()
        if cuenta is None:
            raise ValueError(f"No existe la cuenta con id={aid}.")
        cuentas_bloqueadas[aid] = cuenta

    # ── 4. Verificar fondos (opcional) ────────────────────────────────────────
    # Con las cuentas ya bloqueadas, el balance que leemos es el "verdadero"
    # balance en este momento — ningún otro hilo puede modificarlo hasta que
    # hagamos commit.
    if validar_fondos:
        # Calcular el movimiento neto por cuenta en esta transacción
        movimiento_neto: dict[int, Decimal] = {}
        for e, a in zip(entries, amounts):
            aid = int(e["account_id"])
            movimiento_neto[aid] = movimiento_neto.get(aid, ZERO) + a

        for aid, movimiento in movimiento_neto.items():
            if movimiento < ZERO:   # solo nos importan los débitos
                balance_actual     = get_balance(session, aid)
                balance_proyectado = balance_actual + movimiento
                if balance_proyectado < ZERO:
                    cuenta = cuentas_bloqueadas[aid]
                    raise InsufficientFundsError(
                        f"Fondos insuficientes en '{cuenta.code}' (id={aid}): "
                        f"saldo ${balance_actual:.2f}, "
                        f"movimiento {movimiento:+.2f}, "
                        f"proyectado ${balance_proyectado:.2f} (no puede ser negativo)."
                    )

    # ── 5. Insertar transaction + entries atómicamente ────────────────────────
    txn = Transaction(description=description)
    session.add(txn)
    session.flush()

    for e, amount in zip(entries, amounts):
        session.add(Entry(
            transaction_id = txn.id,
            account_id     = int(e["account_id"]),
            amount         = amount,
        ))

    # ── 6. Audit log — registro automático ────────────────────────────────────
    _log_audit(session, AuditEventType.TRANSACCION_CREADA, txn.id, description)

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


# ── Auditoría (Fase 4) ────────────────────────────────────────────────────────

def _log_audit(
    session:        Session,
    evento:         AuditEventType,
    transaction_id: int,
    detalle:        str,
) -> AuditLog:
    """
    Registra un evento en el log de auditoría.
    Función interna — se llama automáticamente desde record_transaction
    y reverse_transaction. No se debe llamar directamente desde fuera.
    """
    entry = AuditLog(
        evento=evento,
        transaction_id=transaction_id,
        detalle=detalle,
    )
    session.add(entry)
    session.flush()
    return entry


def reverse_transaction(session: Session, original_id: int) -> Transaction:
    """
    Crea una transacción de reversión para anular la transacción original.

    La transacción original NO se modifica ni se borra (inmutabilidad).
    La reversión tiene los mismos asientos pero con montos negados,
    y su campo reverses_id apunta a la original.

    Genera tres entradas en el audit log:
      - TRANSACCION_CREADA    para la reversión (vía record_transaction)
      - TRANSACCION_REVERTIDA para la original

    Raises:
        ValueError: si la transacción original no existe.
        ValueError: si la transacción ya fue revertida anteriormente.
                    (garantizado también por UNIQUE constraint en reverses_id)
    """
    # ── Buscar la transacción original ────────────────────────────────────────
    original = session.get(Transaction, original_id)
    if original is None:
        raise ValueError(f"No existe la transacción con id={original_id}.")

    # ── Verificar que no fue revertida ya ─────────────────────────────────────
    ya_revertida = session.execute(
        select(Transaction).where(Transaction.reverses_id == original_id)
    ).scalar_one_or_none()

    if ya_revertida is not None:
        raise ValueError(
            f"La transacción #{original_id} ya fue revertida "
            f"(ver reversión #{ya_revertida.id})."
        )

    # ── Cargar los entries originales ─────────────────────────────────────────
    entries_originales = session.execute(
        select(Entry).where(Entry.transaction_id == original_id)
    ).scalars().all()

    if not entries_originales:
        raise ValueError(
            f"La transacción #{original_id} no tiene asientos; "
            "no se puede revertir."
        )

    # ── Crear la transacción de reversión ─────────────────────────────────────
    # Los asientos tienen los mismos account_id pero montos negados.
    # No se validan fondos: las reversiones siempre cuadran por construcción.
    reversal = record_transaction(
        session,
        description = f"REVERSIÓN de transacción #{original_id}: {original.description}",
        entries     = [
            {"account_id": e.account_id, "amount": -Decimal(str(e.amount))}
            for e in entries_originales
        ],
        validar_fondos = False,   # innecesario: -(-x) + (-x) = 0 siempre
    )

    # ── Marcar la reversión con el id de la original ──────────────────────────
    reversal.reverses_id = original_id
    session.flush()

    # ── Audit: registrar que la ORIGINAL fue revertida ────────────────────────
    _log_audit(
        session,
        AuditEventType.TRANSACCION_REVERTIDA,
        original_id,
        f"Revertida por transacción #{reversal.id}",
    )

    return reversal


def get_audit_log(
    session:        Session,
    transaction_id: int | None = None,
    evento:         AuditEventType | None = None,
    limit:          int = 200,
) -> list[AuditLog]:
    """
    Devuelve entradas del log de auditoría, ordenadas por fecha ascendente.
    Filtra opcionalmente por transaction_id y/o tipo de evento.
    """
    q = select(AuditLog).order_by(AuditLog.created_at)
    if transaction_id is not None:
        q = q.where(AuditLog.transaction_id == transaction_id)
    if evento is not None:
        q = q.where(AuditLog.evento == evento)
    q = q.limit(limit)
    return list(session.execute(q).scalars().all())
