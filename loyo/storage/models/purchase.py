from datetime import datetime

from sqlalchemy import JSON, BigInteger, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class PurchaseFields:
    purchase_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    product_id: Mapped[str | None] = mapped_column(String(128))
    product_title: Mapped[str | None] = mapped_column(Text)
    price: Mapped[int | None]
    status: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime | None]
    confirmed_by: Mapped[int | None] = mapped_column(BigInteger)
    awarded_points: Mapped[int | None]
    confirmed_at: Mapped[datetime | None]


class Pending(PurchaseFields, Base):
    __tablename__ = "pending"
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    payload: Mapped[dict | None] = mapped_column(JSON)


class PurchaseHistory(PurchaseFields, Base):
    __tablename__ = "purchase_history"
    __table_args__ = (
        Index("ix_purchase_history_purchase_id", "purchase_id"),
        Index("ix_purchase_history_product_id", "product_id"),
        Index("ix_purchase_history_payload", "payload", postgresql_using="gin"),
    )
    user_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    payload: Mapped[dict | None] = mapped_column(JSONB)


class TaxReceipt(Base):
    __tablename__ = "tax_receipts"
    purchase_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    inn: Mapped[str] = mapped_column(String(12))
    receipt_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    admin_id: Mapped[int] = mapped_column(BigInteger)
    requested_at: Mapped[datetime]
