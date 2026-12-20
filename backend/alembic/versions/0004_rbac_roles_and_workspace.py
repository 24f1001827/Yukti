"""Add RBAC role and workspace_owner_id to users

Revision ID: 0004_rbac_roles_and_workspace
Revises: 0003_report_schedules_and_runs
Create Date: 2026-12-04
"""
from alembic import op
import sqlalchemy as sa


revision = "0004_rbac_roles_and_workspace"
down_revision = "0003_report_schedules_and_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c["name"] for c in inspector.get_columns("users")}

    if "role" not in existing_cols:
        op.add_column("users", sa.Column("role", sa.String(), nullable=False, server_default="owner"))
    if "workspace_owner_id" not in existing_cols:
        op.add_column("users", sa.Column("workspace_owner_id", sa.Integer(), nullable=True))

    if bind.dialect.name != "sqlite":
        fks = {fk["name"] for fk in inspector.get_foreign_keys("users")}
        if "fk_users_workspace_owner" not in fks:
            op.create_foreign_key("fk_users_workspace_owner", "users", "users", ["workspace_owner_id"], ["id"])

    if bind.dialect.name == "sqlite":
        op.execute("UPDATE users SET role = 'admin' WHERE is_admin = 1")
    else:
        op.execute("UPDATE users SET role = 'admin' WHERE is_admin IS TRUE")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        op.drop_constraint("fk_users_workspace_owner", "users", type_="foreignkey")
    op.drop_column("users", "workspace_owner_id")
    op.drop_column("users", "role")
