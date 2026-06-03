"""
demo_fase4.py — Demostración de inmutabilidad y registro de auditoría.

Muestra:
  1. Crear una transacción (con error intencional).
  2. Revertirla — la original no se borra, se crea la contrapartida.
  3. Verificar que ambas existen en la DB (inmutabilidad).
  4. Ver el log de auditoría con las tres entradas que se generaron.
  5. Intentar revertir de nuevo → el sistema lo rechaza (409).
  6. Balance final: vuelve a cero porque la reversión canceló la original.

Correr:
    python src/demo_fase4.py
"""

import sys
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, str(Path(__file__).parent))

from ledger import (
    create_account,
    get_audit_log,
    get_balance,
    get_session,
    init_db,
    record_transaction,
    reverse_transaction,
)
from modelos import AccountType, Transaction

LINE = "─" * 62


def main() -> None:
    init_db()

    print(f"\n{'═' * 62}")
    print("  Ledger Contable — Demo Fase 4: Inmutabilidad y Auditoría")
    print(f"{'═' * 62}\n")

    with get_session() as session:

        # ── Setup: cuentas y saldo inicial ────────────────────────────────
        caja    = create_account(session, "CAJA_F4",    "Caja",    AccountType.ASSET)
        gastos  = create_account(session, "GASTOS_F4",  "Gastos",  AccountType.EXPENSE)
        capital = create_account(session, "CAPITAL_F4", "Capital", AccountType.EQUITY)
        session.flush()

        # Dar saldo inicial a CAJA
        record_transaction(session, "Saldo inicial", [
            {"account_id": caja.id,    "amount": Decimal("5000")},
            {"account_id": capital.id, "amount": Decimal("-5000")},
        ])

        print(f"  Saldo inicial: CAJA = ${get_balance(session, caja.id):,.2f}\n")

        # ── 1. Transacción errónea ─────────────────────────────────────────
        print(f"▶ 1. Registrando transacción con error intencional...")
        txn_error = record_transaction(
            session,
            "Compra errónea de insumos — $1.200",
            [
                {"account_id": caja.id,   "amount": Decimal("-1200")},
                {"account_id": gastos.id, "amount": Decimal("1200")},
            ],
        )
        print(f"   Transacción #{txn_error.id} creada.")
        print(f"   CAJA: ${get_balance(session, caja.id):,.2f}  "
              f"| GASTOS: ${get_balance(session, gastos.id):,.2f}")

        # ── 2. Revertir ────────────────────────────────────────────────────
        print(f"\n▶ 2. Revirtiendo transacción #{txn_error.id}...")
        reversal = reverse_transaction(session, txn_error.id)
        print(f"   Transacción de reversión #{reversal.id} creada.")
        print(f"   CAJA: ${get_balance(session, caja.id):,.2f}  "
              f"| GASTOS: ${get_balance(session, gastos.id):,.2f}")

        # ── 3. Verificar inmutabilidad ─────────────────────────────────────
        print(f"\n{LINE}")
        print(f"\n▶ 3. Verificación de inmutabilidad — transacciones en DB:\n")
        todas = session.query(Transaction).order_by(Transaction.id).all()
        for txn in todas:
            tipo = (
                "[REVERSIÓN]" if txn.reverses_id
                else "[SALDO INICIAL]" if "inicial" in txn.description.lower()
                else "[ACTIVA]"
            )
            print(f"   #{txn.id} {tipo:<15}  {txn.description}")
            if txn.reverses_id:
                print(f"         ↳ revierte a la transacción #{txn.reverses_id}")

        print(f"\n   Total en DB: {len(todas)} transacciones "
              f"(la errónea NO fue borrada ✓)")

        # ── 4. Log de auditoría ────────────────────────────────────────────
        print(f"\n{LINE}")
        print(f"\n▶ 4. Log de auditoría (todas las entradas):\n")
        log = get_audit_log(session)
        for entrada in log:
            print(f"   [{entrada.created_at.strftime('%H:%M:%S')}]  "
                  f"{entrada.evento.value:<30}  txn=#{entrada.transaction_id}  "
                  f"{entrada.detalle}")

        # ── 5. Intentar revertir de nuevo ──────────────────────────────────
        print(f"\n{LINE}")
        print(f"\n▶ 5. Intentando revertir #{txn_error.id} por segunda vez...\n")
        try:
            reverse_transaction(session, txn_error.id)
            print("   ❌ ERROR: se permitió una doble reversión — esto no debería pasar.")
        except ValueError as err:
            print(f"   ✅ Rechazado correctamente: {err}")

        # ── 6. Balance final ───────────────────────────────────────────────
        print(f"\n{LINE}")
        print(f"\n▶ 6. Saldos finales (la reversión canceló el error):\n")
        for code, account_id in [("CAJA", caja.id), ("GASTOS", gastos.id),
                                  ("CAPITAL", capital.id)]:
            saldo = get_balance(session, account_id)
            print(f"   {code:<12} ${saldo:>10,.2f}")

        saldo_caja_final = get_balance(session, caja.id)
        saldo_gastos_final = get_balance(session, gastos.id)
        assert saldo_caja_final == Decimal("5000"), "¡El saldo de CAJA debería volver a $5.000!"
        assert saldo_gastos_final == Decimal("0"),  "¡GASTOS debería quedar en $0!"
        print(f"\n   ✅ Saldo restaurado a $5.000 tras la reversión.")

    print(f"\n{'═' * 62}\n")


if __name__ == "__main__":
    main()
