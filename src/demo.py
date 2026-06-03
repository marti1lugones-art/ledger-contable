"""
demo.py — Demostración del núcleo contable de doble entrada.

Muestra:
  1. Creación de cuentas de distintos tipos.
  2. Registro de transacciones válidas y cómo cambian los saldos.
  3. Intento de registrar una transacción que NO cuadra → el sistema la rechaza.

Correr desde la raíz del proyecto:
    python src/demo.py
"""

import sys
from decimal import Decimal
from pathlib import Path

# Permite correr como "python src/demo.py" desde la raíz
sys.path.insert(0, str(Path(__file__).parent))

from ledger import (
    TransactionImbalanceError,
    create_account,
    get_balance,
    get_session,
    init_db,
    record_transaction,
)
from modelos import AccountType

LINE = "─" * 62


def fmt(amount: Decimal) -> str:
    """Formatea un monto con signo y dos decimales."""
    return f"{amount:+,.2f}"


def mostrar_saldos(session, cuentas: dict[str, int]) -> None:
    """Imprime una tabla de saldos actuales."""
    print(f"\n  {'Código':<20} {'Saldo':>14}")
    print(f"  {'─'*20} {'─'*14}")
    for code, account_id in cuentas.items():
        balance = get_balance(session, account_id)
        print(f"  {code:<20} {fmt(balance):>14}")


def main() -> None:
    init_db()

    print(f"\n{'═' * 62}")
    print("  Ledger Contable — Demo de doble entrada")
    print(f"{'═' * 62}\n")

    with get_session() as session:

        # ── 1. Crear cuentas ──────────────────────────────────────────────
        print("▶ Creando cuentas contables...\n")

        cuentas_def = [
            ("CAJA",         "Caja / Efectivo",         AccountType.ASSET),
            ("BANCO",        "Cuenta Bancaria",          AccountType.ASSET),
            ("CAPITAL",      "Capital Social",           AccountType.EQUITY),
            ("VENTAS",       "Ingresos por Ventas",      AccountType.INCOME),
            ("GASTOS_VARIOS","Gastos Varios",            AccountType.EXPENSE),
            ("PROVEEDORES",  "Deuda con Proveedores",    AccountType.LIABILITY),
        ]

        ids: dict[str, int] = {}
        for code, name, atype in cuentas_def:
            acc = create_account(session, code, name, atype)
            ids[code] = acc.id
            print(f"  [{acc.id}] {code:<20} ({atype.value})")

        # Saldos iniciales (todos en cero)
        print(f"\n  Saldos iniciales:")
        mostrar_saldos(session, ids)

        # ── 2. Transacciones válidas ──────────────────────────────────────
        print(f"\n{LINE}")

        # Transacción 1: Aporte inicial de capital
        desc = "Aporte inicial de capital — $50.000"
        print(f"\n▶ Transacción 1: {desc}")
        entries = [
            {"account_id": ids["CAJA"],    "amount": Decimal("50000.00")},
            {"account_id": ids["CAPITAL"], "amount": Decimal("-50000.00")},
        ]
        for e in entries:
            print(f"   {e['amount']:>+14,.2f}  →  cuenta id={e['account_id']}")
        print(f"   {'─'*25}")
        total = sum(Decimal(str(e["amount"])) for e in entries)
        print(f"   {'Suma:':>14} {total:>+14,.2f}  {'✓' if total == 0 else '✗'}")

        txn1 = record_transaction(session, desc, entries)
        print(f"   Transacción registrada: #{txn1.id}")
        mostrar_saldos(session, ids)

        # Transacción 2: Venta de servicios al contado
        desc = "Venta de servicios al contado — $15.000"
        print(f"\n▶ Transacción 2: {desc}")
        entries = [
            {"account_id": ids["CAJA"],   "amount": Decimal("15000.00")},
            {"account_id": ids["VENTAS"], "amount": Decimal("-15000.00")},
        ]
        for e in entries:
            print(f"   {e['amount']:>+14,.2f}  →  cuenta id={e['account_id']}")
        total = sum(Decimal(str(e["amount"])) for e in entries)
        print(f"   {'Suma:':>14} {total:>+14,.2f}  ✓")
        txn2 = record_transaction(session, desc, entries)
        print(f"   Transacción registrada: #{txn2.id}")
        mostrar_saldos(session, ids)

        # Transacción 3: Pago de sueldos con transferencia bancaria
        desc = "Pago de sueldos — $8.000"
        print(f"\n▶ Transacción 3: {desc}")
        entries = [
            {"account_id": ids["GASTOS_VARIOS"], "amount": Decimal("8000.00")},
            {"account_id": ids["BANCO"],         "amount": Decimal("-8000.00")},
        ]
        # Nota: BANCO no tiene saldo previo → quedará negativo (deuda técnica),
        # lo cual es válido; en un sistema real el banco tendría un saldo inicial.
        for e in entries:
            print(f"   {e['amount']:>+14,.2f}  →  cuenta id={e['account_id']}")
        total = sum(Decimal(str(e["amount"])) for e in entries)
        print(f"   {'Suma:':>14} {total:>+14,.2f}  ✓")
        txn3 = record_transaction(session, desc, entries)
        print(f"   Transacción registrada: #{txn3.id}")
        mostrar_saldos(session, ids)

        # Transacción 4: Compra a proveedor (transacción de 3 asientos)
        desc = "Compra de insumos a proveedor — $3.000 (pago parcial)"
        print(f"\n▶ Transacción 4: {desc}")
        entries = [
            {"account_id": ids["GASTOS_VARIOS"], "amount": Decimal("3000.00")},
            {"account_id": ids["CAJA"],          "amount": Decimal("-1500.00")},
            {"account_id": ids["PROVEEDORES"],   "amount": Decimal("-1500.00")},
        ]
        for e in entries:
            print(f"   {e['amount']:>+14,.2f}  →  cuenta id={e['account_id']}")
        total = sum(Decimal(str(e["amount"])) for e in entries)
        print(f"   {'Suma:':>14} {total:>+14,.2f}  ✓")
        txn4 = record_transaction(session, desc, entries)
        print(f"   Transacción registrada: #{txn4.id}")
        mostrar_saldos(session, ids)

        # ── 3. Transacción INVÁLIDA ───────────────────────────────────────
        print(f"\n{LINE}")
        print("\n⚠  Intentando registrar una transacción que NO cuadra...\n")

        desc_inv = "Cobro mal ingresado (error intencional)"
        entries_inv = [
            {"account_id": ids["CAJA"],   "amount": Decimal("1000.00")},
            {"account_id": ids["VENTAS"], "amount": Decimal("500.00")},   # debería ser -1000
        ]
        total_inv = sum(Decimal(str(e["amount"])) for e in entries_inv)
        print(f"   Descripción: {desc_inv}")
        for e in entries_inv:
            print(f"   {e['amount']:>+14,.2f}  →  cuenta id={e['account_id']}")
        print(f"   {'Suma:':>14} {total_inv:>+14,.2f}  ✗  (debería ser 0)")
        print()

        try:
            record_transaction(session, desc_inv, entries_inv)
            print("   ❌ ERROR: se registró una transacción inválida — esto no debería ocurrir.")
        except TransactionImbalanceError as err:
            print(f"   ✅ Transacción rechazada correctamente.")
            print(f"      {err}")

        # ── 4. Verificar que los saldos no cambiaron ──────────────────────
        print(f"\n▶ Saldos finales (no deben haber cambiado por el intento fallido):")
        mostrar_saldos(session, ids)

        # ── 5. Verificación del invariante ────────────────────────────────
        print(f"\n{LINE}")
        print("\n▶ Verificación del invariante: suma de TODOS los saldos = 0\n")
        total_sistema = sum(
            get_balance(session, account_id)
            for account_id in ids.values()
        )
        simbolo = "✅" if total_sistema == Decimal("0") else "❌"
        print(f"   Suma total del sistema: {fmt(total_sistema)}")
        print(f"   {simbolo} El dinero total del sistema {'es cero (correcto)' if total_sistema == 0 else 'NO es cero (error grave)'}")

    print(f"\n{'═' * 62}\n")


if __name__ == "__main__":
    main()
