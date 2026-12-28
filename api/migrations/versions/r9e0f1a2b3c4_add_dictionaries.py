"""add dictionaries and web dictionary preference

Revision ID: r9e0f1a2b3c4
Revises: q8d9e0f1a2b3
Create Date: 2026-12-28 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "r9e0f1a2b3c4"
down_revision: Union[str, None] = "q8d9e0f1a2b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column("web_dictionary", sa.Text(), nullable=True),
    )

    op.create_table(
        "dictionaries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=True),
        sa.Column("target_language", sa.Text(), nullable=True),
        sa.Column("version", sa.Text(), nullable=True),
        sa.Column("format", sa.Text(), nullable=True),
        sa.Column("format_version", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column(
            "entry_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "meta", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "imported_at",
            sa.TIMESTAMP(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )

    op.create_table(
        "dictionary_entries",
        sa.Column("dictionary_id", sa.Integer(), nullable=False),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("lemma", sa.Text(), nullable=False),
        sa.Column("lemma_key", sa.Text(), nullable=False),
        sa.Column("pos", sa.Text(), nullable=False),
        sa.Column("freq_rank", sa.Integer(), nullable=True),
        sa.Column("ipa", sa.Text(), nullable=True),
        sa.Column("ipa_uk", sa.Text(), nullable=True),
        sa.Column("ipa_us", sa.Text(), nullable=True),
        sa.Column("sound_note", sa.Text(), nullable=True),
        sa.Column("example", sa.Text(), nullable=True),
        sa.Column("example_translation", sa.Text(), nullable=True),
        sa.Column(
            "primary_sense",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("translation_source", sa.Text(), nullable=False),
        sa.Column(
            "enriched",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.ForeignKeyConstraint(
            ["dictionary_id"],
            ["dictionaries.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("dictionary_id", "id"),
    )
    op.create_index(
        "ix_dictionary_entries_lookup",
        "dictionary_entries",
        ["dictionary_id", "lemma_key"],
    )

    op.create_table(
        "dictionary_senses",
        sa.Column("dictionary_id", sa.Integer(), nullable=False),
        sa.Column("entry_id", sa.BigInteger(), nullable=False),
        sa.Column("ord", sa.Integer(), nullable=False),
        sa.Column("translation", sa.Text(), nullable=False),
        sa.Column("translation_key", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["dictionary_id", "entry_id"],
            ["dictionary_entries.dictionary_id", "dictionary_entries.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("dictionary_id", "entry_id", "ord"),
    )
    op.create_index(
        "ix_dictionary_senses_translation_key",
        "dictionary_senses",
        ["dictionary_id", "translation_key"],
    )

    op.create_table(
        "dictionary_forms",
        sa.Column("dictionary_id", sa.Integer(), nullable=False),
        sa.Column("form_key", sa.Text(), nullable=False),
        sa.Column("entry_id", sa.BigInteger(), nullable=False),
        sa.Column("form", sa.Text(), nullable=False),
        sa.Column("tags", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["dictionary_id", "entry_id"],
            ["dictionary_entries.dictionary_id", "dictionary_entries.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "dictionary_id", "form_key", "entry_id", "form"
        ),
    )
    op.create_index(
        "ix_dictionary_forms_form_key",
        "dictionary_forms",
        ["dictionary_id", "form_key"],
    )


def downgrade() -> None:
    op.drop_index("ix_dictionary_forms_form_key", table_name="dictionary_forms")
    op.drop_table("dictionary_forms")
    op.drop_index(
        "ix_dictionary_senses_translation_key", table_name="dictionary_senses"
    )
    op.drop_table("dictionary_senses")
    op.drop_index(
        "ix_dictionary_entries_lookup", table_name="dictionary_entries"
    )
    op.drop_table("dictionary_entries")
    op.drop_table("dictionaries")
    op.drop_column("user_preferences", "web_dictionary")
