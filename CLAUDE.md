 # Ledger Contable de Doble Entrada (servicio)

## Qué es
Un servicio (API) que lleva la contabilidad de sistemas que mueven
dinero. Registra transacciones con DOBLE ENTRADA: cada operación toca
al menos dos cuentas y siempre cuadra (lo que sale de un lado entra al
otro). Garantiza correctitud financiera: nunca aparece ni desaparece
dinero, ni siquiera bajo operaciones simultáneas.

## Alcance del MVP (NO agregar nada fuera de esto sin que yo lo pida)
- Cuentas y asientos contables (entries) con doble entrada.
- Toda transacción es atómica: o se aplica entera, o no se aplica nada.
- Regla invariable: la suma de los movimientos de una transacción es
  cero. Si no cuadra, se rechaza.
- Manejo correcto de concurrencia: operaciones simultáneas sobre la
  misma cuenta nunca dejan saldos inconsistentes.
- Historial inmutable: los asientos no se borran ni editan; los errores
  se corrigen con asientos nuevos.
- API REST para crear cuentas, registrar transacciones, consultar
  saldos e historial.
- Dashboard web para visualizar cuentas, saldos y balance general.
- SIN dinero real, SIN integración con bancos, SIN regulación (es una
  demo de portfolio, no un sistema de producción con fondos reales).

## Construcción por fases (una a la vez, NO todo junto)
- Fase 1: modelo de datos + doble entrada básica (núcleo contable).
- Fase 2: API REST de cuentas y transacciones (atómicas).
- Fase 3: concurrencia y correctitud bajo carga (bloqueos, pruebas
  concurrentes). FASE CLAVE.
- Fase 4: inmutabilidad y registro de auditoría.
- Fase 5: dashboard web.

## Stack
- Backend: Python + FastAPI
- Base de datos: PostgreSQL (transacciones y bloqueos reales)
- Frontend: React + Vite

## Reglas de calidad
- La correctitud es lo primero: NUNCA permitir que el dinero total del
  sistema cambie por un error. Toda transacción cuadra o se rechaza.
- Atomicidad: usar transacciones de base de datos; nunca dejar una
  operación a medias.
- Concurrencia: usar bloqueos a nivel de base de datos para que
  operaciones simultáneas no produzcan saldos imposibles.
- Inmutabilidad: no borrar ni editar asientos; corregir con nuevos.
- Cada decisión de diseño prioriza que sea imposible perder o crear
  dinero por error.