"""Initial Night Watch schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-10
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sessions",
        sa.Column("session_id", sa.String(length=128), primary_key=True),
        sa.Column("night_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("night_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("gap_timeout_ms", sa.Integer(), nullable=False, server_default="1500"),
        sa.Column("hold_capacity_per_hour", sa.Integer(), nullable=False),
        sa.Column("expected_seq", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("active_ruleset_id", sa.Integer(), nullable=True),
        sa.Column("default_decision", sa.String(length=16), nullable=False, server_default="APPROVE"),
        sa.Column("default_reason", sa.String(length=64), nullable=False, server_default="NONE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(length=128), sa.ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=128), nullable=False),
        sa.Column("customer_id", sa.String(length=128), nullable=False),
        sa.Column("opening_balance", sa.BigInteger(), nullable=False),
        sa.Column("available_balance", sa.BigInteger(), nullable=False),
        sa.Column("is_frozen", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("session_id", "account_id", name="uq_accounts_session_account"),
    )
    op.create_index("ix_accounts_session_account", "accounts", ["session_id", "account_id"])
    op.create_index("ix_accounts_session_customer", "accounts", ["session_id", "customer_id"])

    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(length=128), sa.ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("event_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("account_id", sa.String(length=128), nullable=True),
        sa.Column("customer_id", sa.String(length=128), nullable=True),
        sa.Column("counterparty_account_id", sa.String(length=128), nullable=True),
        sa.Column("device_id", sa.String(length=128), nullable=True),
        sa.Column("card_id", sa.String(length=128), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("processing_status", sa.String(length=32), nullable=False, server_default="PROCESSED"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("session_id", "seq", name="uq_events_session_seq"),
    )
    op.create_index("ix_events_session_seq", "events", ["session_id", "seq"])
    op.create_index("ix_events_session_type", "events", ["session_id", "event_type"])
    op.create_index("ix_events_session_ts", "events", ["session_id", "event_ts"])
    op.create_index("ix_events_session_account", "events", ["session_id", "account_id"])
    op.create_index("ix_events_session_customer", "events", ["session_id", "customer_id"])
    op.create_index("ix_events_session_counterparty", "events", ["session_id", "counterparty_account_id"])

    op.create_table(
        "event_responses",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(length=128), sa.ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=False),
        sa.Column("response_json", sa.JSON(), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("session_id", "seq", name="uq_event_responses_session_seq"),
    )
    op.create_index("ix_event_responses_session_seq", "event_responses", ["session_id", "seq"])

    op.create_table(
        "rulesets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(length=128), sa.ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_seq", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=128), nullable=False),
        sa.Column("original_json", sa.JSON(), nullable=False),
        sa.Column("compiled_json", sa.JSON(), nullable=True),
        sa.Column("compilation_status", sa.String(length=32), nullable=False),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rulesets_session_seq", "rulesets", ["session_id", "source_seq"])

    op.create_table(
        "holds",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(length=128), sa.ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_seq", sa.Integer(), nullable=False),
        sa.Column("source_account_id", sa.String(length=128), nullable=False),
        sa.Column("receiving_account_id", sa.String(length=128), nullable=True),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("dhaka_date", sa.Date(), nullable=False),
        sa.Column("dhaka_hour", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="OPEN"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("session_id", "source_seq", name="uq_holds_session_source_seq"),
    )
    op.create_index("ix_holds_session_source_seq", "holds", ["session_id", "source_seq"])

    op.create_table(
        "hourly_hold_usage",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(length=128), sa.ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False),
        sa.Column("dhaka_date", sa.Date(), nullable=False),
        sa.Column("dhaka_hour", sa.Integer(), nullable=False),
        sa.Column("used_capacity", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("session_id", "dhaka_date", "dhaka_hour", name="uq_hold_usage_session_hour"),
    )
    op.create_index("ix_hold_usage_session_hour", "hourly_hold_usage", ["session_id", "dhaka_date", "dhaka_hour"])

    op.create_table(
        "confirmed_fraud_counterparties",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(length=128), sa.ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False),
        sa.Column("payee_account_id", sa.String(length=128), nullable=False),
        sa.Column("confirmed_by_seq", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("session_id", "payee_account_id", name="uq_confirmed_fraud_session_payee"),
    )
    op.create_index(
        "ix_confirmed_fraud_session_payee",
        "confirmed_fraud_counterparties",
        ["session_id", "payee_account_id"],
    )


def downgrade() -> None:
    op.drop_table("confirmed_fraud_counterparties")
    op.drop_table("hourly_hold_usage")
    op.drop_table("holds")
    op.drop_table("rulesets")
    op.drop_table("event_responses")
    op.drop_table("events")
    op.drop_table("accounts")
    op.drop_table("sessions")
