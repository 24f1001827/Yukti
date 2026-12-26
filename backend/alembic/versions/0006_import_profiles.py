"""Add import_profiles table for Smart Data Importer format memory

Revision ID: 0006_import_profiles
Revises: 0005_user_is_active
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa


revision = "0006_import_profiles"
down_revision = "0005_user_is_active"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "import_profiles" not in inspector.get_table_names():
        op.create_table(
            "import_profiles",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("signature", sa.String(), nullable=False),
            sa.Column("source_hint", sa.String(), nullable=True),
            sa.Column("mapping", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("user_id", "signature", name="uq_user_import_signature"),
        )
        op.create_index("ix_import_profiles_user_id", "import_profiles", ["user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "import_profiles" in inspector.get_table_names():
        op.drop_index("ix_import_profiles_user_id", table_name="import_profiles")
        op.drop_table("import_profiles")
