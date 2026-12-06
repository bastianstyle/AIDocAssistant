"""Add document_pages table for extracted page-level text inspection.

Revision ID: 0002_add_document_pages
Revises: 0001_initial_schema
Create Date: 2026-12-06 17:35:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from app.models.base import GUID

# revision identifiers, used by Alembic.
revision: str = "0002_add_document_pages"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create document_pages table."""
    op.create_table(
        "document_pages",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("document_id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("page_index", sa.Integer(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("section_title", sa.String(length=255), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"], ["documents.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_document_pages_document_id",
        "document_pages",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        "ix_document_pages_user_id",
        "document_pages",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop document_pages table."""
    op.drop_index("ix_document_pages_user_id", table_name="document_pages")
    op.drop_index("ix_document_pages_document_id", table_name="document_pages")
    op.drop_table("document_pages")
