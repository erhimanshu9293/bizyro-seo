"""Auth sessions, password reset tokens, and email client discovery suggestions.

Revision ID: 0003_auth_sessions_and_discovery
Revises: 0002_multi_tenant_full_schema
Create Date: 2026-12-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_auth_sessions_and_discovery"
down_revision: Union[str, None] = "0002_multi_tenant_full_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("agency_id", sa.Integer(), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=128), nullable=False),
        sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("refresh_token_hash"),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("ix_user_sessions_agency_id", "user_sessions", ["agency_id"])
    op.create_index("ix_user_sessions_is_revoked", "user_sessions", ["is_revoked"])

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])

    op.create_table(
        "discovered_client_suggestions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("agency_id", sa.Integer(), nullable=False),
        sa.Column("integration_id", sa.Integer(), nullable=True),
        sa.Column("suggested_name", sa.String(length=255), nullable=False),
        sa.Column("suggested_domain", sa.String(length=255), nullable=True),
        sa.Column("github_repo_hint", sa.String(length=255), nullable=True),
        sa.Column("source_subject", sa.String(length=255), nullable=True),
        sa.Column("duplicate_of_client_id", sa.Integer(), nullable=True),
        sa.Column("confirmed_client_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["confirmed_client_id"], ["clients.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["duplicate_of_client_id"], ["clients.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["integration_id"], ["integrations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_discovered_client_suggestions_agency_id",
        "discovered_client_suggestions",
        ["agency_id"],
    )
    op.create_index(
        "ix_discovered_client_suggestions_status",
        "discovered_client_suggestions",
        ["status"],
    )


def downgrade() -> None:
    op.drop_table("discovered_client_suggestions")
    op.drop_table("password_reset_tokens")
    op.drop_table("user_sessions")
