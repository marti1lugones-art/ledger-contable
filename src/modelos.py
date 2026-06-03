"""
modelos.py — Definición de tablas del ledger contable.

Tres entidades:
  Account     → una cuenta contable (CAJA, VENTAS, etc.)
  Transaction → grupo de asientos que representan un hecho económico
  Entry       → un asiento individual: qué cuenta se mueve, cuánto

Diseño de doble entrada (sign-based):
  Cada Entry.amount puede ser positivo o negativo.
  Para que una Transaction sea válida: sum(entry.amount) == 0.
  El saldo de una Account = sum(entry.amount) de todos sus entries.

Sobre los montos:
  Usamos Numeric(18, 2) en lugar de float para evitar errores de punto
  flotante. En Python, SQLAlchemy devuelve objetos Decimal para columnas
  Numeric cuando asdecimal=True (comportamiento por defecto).
  En PostgreSQL (Fase 3), NUMERIC es nativo y exacto.
"""

from datetime import datetime, timezone
from enum import Enum as PyEnum

from sqlalchemy import (
    Column, DateTime, Enum, ForeignKey, Integer, Numeric, String,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class AccountType(PyEnum):
    ASSET      = "asset"       # Activo     (CAJA, BANCO, CUENTAS_POR_COBRAR)
    LIABILITY  = "liability"   # Pasivo     (PROVEEDORES, DEUDAS)
    EQUITY     = "equity"      # Patrimonio (CAPITAL, RESERVAS)
    INCOME     = "income"      # Ingreso    (VENTAS, HONORARIOS)
    EXPENSE    = "expense"     # Gasto      (SUELDOS, ALQUILER)


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    code         = Column(String(50),  unique=True, nullable=False)
    name         = Column(String(200), nullable=False)
    account_type = Column(Enum(AccountType), nullable=False)
    created_at   = Column(DateTime(timezone=True), nullable=False,
                          default=lambda: datetime.now(timezone.utc))

    entries      = relationship("Entry", back_populates="account",
                                lazy="select")

    def __repr__(self) -> str:
        return f"<Account {self.code!r} ({self.account_type.value})>"


class Transaction(Base):
    __tablename__ = "transactions"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    description = Column(String(500), nullable=False)
    created_at  = Column(DateTime(timezone=True), nullable=False,
                         default=lambda: datetime.now(timezone.utc))

    entries     = relationship("Entry", back_populates="transaction",
                               lazy="select")

    def __repr__(self) -> str:
        return f"<Transaction #{self.id} {self.description!r}>"


class Entry(Base):
    """
    Un asiento individual.
    amount > 0 → el dinero entra a esta cuenta ("débito")
    amount < 0 → el dinero sale de esta cuenta ("crédito")
    """
    __tablename__ = "entries"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    transaction_id = Column(Integer, ForeignKey("transactions.id"),
                            nullable=False, index=True)
    account_id     = Column(Integer, ForeignKey("accounts.id"),
                            nullable=False, index=True)
    amount         = Column(Numeric(precision=18, scale=2), nullable=False)
    created_at     = Column(DateTime(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc))

    transaction    = relationship("Transaction", back_populates="entries")
    account        = relationship("Account",     back_populates="entries")

    def __repr__(self) -> str:
        return f"<Entry account={self.account_id} amount={self.amount:+}>"
