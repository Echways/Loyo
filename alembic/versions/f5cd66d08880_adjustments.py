"""Record each manual adjustment once per Telegram message."""

import sqlalchemy as sa

from alembic import op

revision = "f5cd66d08880"
down_revision = "e85a5f070c27"


def upgrade():
    op.create_table(
        "adjustments",
        sa.Column("bot_id", sa.BigInteger, primary_key=True),
        sa.Column("admin_id", sa.BigInteger, primary_key=True),
        sa.Column("message_id", sa.BigInteger, primary_key=True),
        sa.Column("user_id", sa.BigInteger, nullable=False),
        sa.Column("delta", sa.Integer, nullable=False),
        sa.Column("rank", sa.Boolean, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade():
    op.drop_table("adjustments")
