"""Persist receipt reservations independently of loyalty transactions."""

import sqlalchemy as sa

from alembic import op

revision = "a6c242248db2"
down_revision = "f5cd66d08880"


def upgrade():
    op.create_table(
        "tax_receipts",
        sa.Column("purchase_id", sa.String(64), primary_key=True),
        sa.Column("inn", sa.String(12), nullable=False),
        sa.Column("receipt_id", sa.String(64), unique=True),
        sa.Column("admin_id", sa.BigInteger, nullable=False),
        sa.Column("requested_at", sa.DateTime(), nullable=False),
    )


def downgrade():
    op.drop_table("tax_receipts")
