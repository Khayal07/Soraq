"""add sources and hand checks

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("places", sa.Column("source", sa.Text()))
    op.add_column("places", sa.Column("source_id", sa.Text()))
    op.add_column("places", sa.Column("source_updated_at", sa.DateTime(timezone=True)))
    op.add_column(
        "places",
        sa.Column(
            "filled_contacts",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    # Until now every place came from OSM.
    op.execute("UPDATE places SET source = 'osm', source_id = osm_type || '/' || osm_id")
    op.alter_column("places", "source", nullable=False)
    op.alter_column("places", "source_id", nullable=False)
    op.alter_column("places", "osm_type", nullable=True)
    op.alter_column("places", "osm_id", nullable=True)
    op.create_unique_constraint("uq_places_source_source_id", "places", ["source", "source_id"])
    op.create_check_constraint("ck_places_source", "places", "source IN ('osm', 'overture')")
    op.create_check_constraint(
        "ck_places_osm_id",
        "places",
        "(source = 'osm') = (osm_type IS NOT NULL AND osm_id IS NOT NULL)"
        " AND (osm_type IS NULL) = (osm_id IS NULL)",
    )

    op.create_table(
        "place_checks",
        sa.Column(
            "place_id",
            sa.BigInteger(),
            sa.ForeignKey("places.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("checked_at", sa.Date(), nullable=False),
        sa.Column("note", sa.Text()),
        sa.CheckConstraint("status IN ('open', 'closed')", name="ck_place_checks_status"),
    )


def downgrade() -> None:
    op.drop_table("place_checks")
    # Before this migration every place had an OSM id, so the others can't stay.
    op.execute("DELETE FROM places WHERE source <> 'osm'")
    op.drop_constraint("ck_places_osm_id", "places")
    op.drop_constraint("ck_places_source", "places")
    op.drop_constraint("uq_places_source_source_id", "places")
    op.alter_column("places", "osm_id", nullable=False)
    op.alter_column("places", "osm_type", nullable=False)
    for column in ("filled_contacts", "source_updated_at", "source_id", "source"):
        op.drop_column("places", column)
