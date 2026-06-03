"""
test_concurrencia.py — Prueba de correctitud bajo carga concurrente.

Escenario:
  - Cuenta FUENTE con $10.000 de saldo inicial
  - Cuenta DESTINO con $0
  - 100 hilos en paralelo, cada uno intenta transferir $150 de FUENTE → DESTINO
  - FUENTE solo puede sostener ⌊10.000 / 150⌋ = 66 transferencias
  - Las 34 restantes deben ser rechazadas (InsufficientFundsError)

Verificaciones al final:
  V1 — saldo(FUENTE) ≥ 0               ninguna cuenta quedó negativa
  V2 — saldo(FUENTE) + saldo(DESTINO) + saldo(CAPITAL) = 0
                                        el dinero total no cambió
  V3 — saldo(FUENTE) = 10.000 - exitosas × 150
                                        la aritmética cuadra exactamente
  V4 — exitosas + rechazadas + errores = 100
                                        ninguna operación se perdió

Por qué SELECT FOR UPDATE previene el bug:
  Sin bloqueo, dos hilos podrían leer el saldo de FUENTE simultáneamente
  ($200), decidir ambos que $150 ≤ $200 y ejecutar — dejando FUENTE en
  $200 - 150 - 150 = -$100 (IMPOSIBLE). Con SELECT FOR UPDATE, el segundo
  hilo espera hasta que el primero haga commit; entonces lee $50, ve que
  $150 > $50 y es rechazado correctamente.

Correr:
    python src/test_concurrencia.py
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, str(Path(__file__).parent))

from ledger import (
    InsufficientFundsError,
    create_account,
    get_balance,
    get_session,
    init_db,
    record_transaction,
)
from modelos import AccountType

# ── Parámetros del test ───────────────────────────────────────────────────────

N_HILOS           = 100
IMPORTE           = Decimal("150.00")
SALDO_INICIAL     = Decimal("10000.00")
MAX_TRANSFERENCIAS = int(SALDO_INICIAL / IMPORTE)   # = 66


# ── Una transferencia en su propia sesión ─────────────────────────────────────

def hacer_transferencia(fuente_id: int, destino_id: int, n: int) -> dict:
    """
    Intenta transferir IMPORTE de fuente → destino.
    Devuelve un dict con el resultado para el informe final.
    """
    try:
        with get_session() as session:
            record_transaction(
                session,
                f"Transferencia concurrente #{n:03d}",
                [
                    {"account_id": fuente_id,  "amount": -IMPORTE},
                    {"account_id": destino_id, "amount":  IMPORTE},
                ],
                validar_fondos=True,   # aquí aplica SELECT FOR UPDATE
            )
        return {"n": n, "exito": True}
    except InsufficientFundsError:
        return {"n": n, "exito": False, "razon": "fondos_insuficientes"}
    except Exception as exc:
        return {"n": n, "exito": False, "razon": f"error_inesperado: {exc}"}


# ── Setup: crear cuentas y saldo inicial ──────────────────────────────────────

def setup() -> tuple[int, int, int]:
    """Crea las cuentas y el saldo inicial. Devuelve sus IDs."""
    with get_session() as session:
        fuente  = create_account(session, "FUENTE",  "Cuenta Fuente",  AccountType.ASSET)
        destino = create_account(session, "DESTINO", "Cuenta Destino", AccountType.ASSET)
        capital = create_account(session, "CAPITAL_C", "Capital (concurrencia)", AccountType.EQUITY)
        session.flush()

        # Dar saldo inicial a FUENTE
        record_transaction(
            session,
            f"Saldo inicial FUENTE: ${SALDO_INICIAL:,.2f}",
            [
                {"account_id": fuente.id,  "amount":  SALDO_INICIAL},
                {"account_id": capital.id, "amount": -SALDO_INICIAL},
            ],
        )
        return fuente.id, destino.id, capital.id


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    init_db()

    LINE = "─" * 62
    print(f"\n{'═' * 62}")
    print("  Prueba de concurrencia — Ledger de doble entrada")
    print(f"{'═' * 62}\n")
    print(f"  Hilos paralelos:       {N_HILOS}")
    print(f"  Importe por hilo:      ${IMPORTE:,.2f}")
    print(f"  Saldo inicial FUENTE:  ${SALDO_INICIAL:,.2f}")
    print(f"  Máx. transferencias:   {MAX_TRANSFERENCIAS}  "
          f"(resto de {N_HILOS - MAX_TRANSFERENCIAS} deben ser rechazadas)")
    print(f"\n{LINE}")

    # Setup
    print("\n  Creando cuentas y saldo inicial...")
    fuente_id, destino_id, capital_id = setup()
    print(f"  FUENTE (id={fuente_id}), DESTINO (id={destino_id}), CAPITAL (id={capital_id})")

    # Ejecutar hilos en paralelo
    print(f"\n  Lanzando {N_HILOS} hilos en paralelo...\n")
    t0 = time.perf_counter()

    resultados = []
    with ThreadPoolExecutor(max_workers=N_HILOS) as executor:
        futures = [
            executor.submit(hacer_transferencia, fuente_id, destino_id, i)
            for i in range(N_HILOS)
        ]
        for future in as_completed(futures):
            res = future.result()
            resultados.append(res)
            estado = "✓" if res["exito"] else "✗"
            print(f"  [{estado}] Hilo #{res['n']:03d}  "
                  f"{'exitoso' if res['exito'] else res.get('razon','?')}")

    duracion = time.perf_counter() - t0

    # Conteos
    exitosas  = sum(1 for r in resultados if r["exito"])
    rechazadas = sum(1 for r in resultados
                     if not r["exito"] and r.get("razon") == "fondos_insuficientes")
    errores   = sum(1 for r in resultados
                    if not r["exito"] and r.get("razon", "").startswith("error_inesperado"))

    if errores:
        print("\n  ⚠  Errores inesperados:")
        for r in resultados:
            if r.get("razon", "").startswith("error_inesperado"):
                print(f"     Hilo #{r['n']}: {r['razon']}")

    # Leer saldos finales
    with get_session() as session:
        saldo_fuente  = get_balance(session, fuente_id)
        saldo_destino = get_balance(session, destino_id)
        saldo_capital = get_balance(session, capital_id)

    # ── Verificaciones ────────────────────────────────────────────────────────
    print(f"\n{LINE}")
    print(f"\n  RESULTADOS\n")
    print(f"  {'Exitosas:':35s} {exitosas:>4}")
    print(f"  {'Rechazadas (fondos insuficientes):':35s} {rechazadas:>4}")
    print(f"  {'Errores inesperados:':35s} {errores:>4}")
    print(f"  {'Duración total:':35s} {duracion:.3f}s")

    print(f"\n  Saldos finales:")
    print(f"    FUENTE:  ${saldo_fuente:>12,.2f}")
    print(f"    DESTINO: ${saldo_destino:>12,.2f}")
    print(f"    CAPITAL: ${saldo_capital:>12,.2f}")

    esperado_fuente = SALDO_INICIAL - exitosas * IMPORTE
    total_sistema   = saldo_fuente + saldo_destino + saldo_capital

    v1 = saldo_fuente >= Decimal("0")
    v2 = total_sistema == Decimal("0")
    v3 = saldo_fuente == esperado_fuente
    v4 = (exitosas + rechazadas + errores) == N_HILOS

    print(f"\n{LINE}")
    print(f"\n  VERIFICACIONES\n")
    print(f"  {'[✓]' if v1 else '[✗]'}  V1 — FUENTE ≥ 0: "
          f"${saldo_fuente:,.2f}  {'OK' if v1 else '← SALDO NEGATIVO — RACE CONDITION'}")
    print(f"  {'[✓]' if v2 else '[✗]'}  V2 — Suma total = 0: "
          f"{total_sistema:+,.2f}  {'OK' if v2 else '← DINERO CREADO/DESTRUIDO — ERROR'}")
    print(f"  {'[✓]' if v3 else '[✗]'}  V3 — Aritmética: "
          f"esperado ${esperado_fuente:,.2f}, obtenido ${saldo_fuente:,.2f}  "
          f"{'OK' if v3 else '← NO CUADRA'}")
    print(f"  {'[✓]' if v4 else '[✗]'}  V4 — 100% operaciones resueltas: "
          f"{exitosas}+{rechazadas}+{errores}={exitosas+rechazadas+errores}  "
          f"{'OK' if v4 else '← FALTAN OPERACIONES'}")

    todas_ok = v1 and v2 and v3 and v4
    print(f"\n  {'✅  TODAS LAS VERIFICACIONES PASARON' if todas_ok else '❌  ALGUNAS VERIFICACIONES FALLARON'}")
    print(f"\n{'═' * 62}\n")

    sys.exit(0 if todas_ok else 1)


if __name__ == "__main__":
    main()
