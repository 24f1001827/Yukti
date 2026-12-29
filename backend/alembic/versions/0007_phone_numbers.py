"""Add mobile phone columns to users and orders

Revision ID: 0007_phone_numbers
Revises: 0006_import_profiles
Create Date: 2026-12-29
"""
from alembic import op
import sqlalchemy as sa


revision = "0007_phone_numbers"
down_revision = "0006_import_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "users" in tables:
        user_cols = {c["name"] for c in inspector.get_columns("users")}
        if "phone" not in user_cols:
            op.add_column("users", sa.Column("phone", sa.String(), nullable=True))

    if "orders" in tables:
        order_cols = {c["name"] for c in inspector.get_columns("orders")}
        if "customer_phone" not in order_cols:
            op.add_column("orders", sa.Column("customer_phone", sa.String(), nullable=True))
        existing_idx = {idx["name"] for idx in inspector.get_indexes("orders")}
        if "ix_orders_customer_phone" not in existing_idx:
            op.create_index("ix_orders_customer_phone", "orders", ["customer_phone"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "orders" in tables:
        existing_idx = {idx["name"] for idx in inspector.get_indexes("orders")}
        if "ix_orders_customer_phone" in existing_idx:
            op.drop_index("ix_orders_customer_phone", table_name="orders")
        order_cols = {c["name"] for c in inspector.get_columns("orders")}
        if "customer_phone" in order_cols:
            op.drop_column("orders", "customer_phone")

    if "users" in tables:
        user_cols = {c["name"] for c in inspector.get_columns("users")}
        if "phone" in user_cols:
            op.drop_column("users", "phone")
