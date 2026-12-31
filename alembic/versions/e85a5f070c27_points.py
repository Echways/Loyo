"""Reject negative balances without silently modifying existing accounts."""

from alembic import op

revision = "e85a5f070c27"
down_revision = "d5deddc91155"


def upgrade():
    op.create_check_constraint(
        "nonnegative_points", "users", "bonus_points >= 0 AND rank_points >= 0"
    )


def downgrade():
    op.drop_constraint("nonnegative_points", "users", type_="check")
