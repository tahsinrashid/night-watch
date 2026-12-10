from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FeatureSpec:
    keyword: str
    event_types: tuple[str, ...]
    match_key: str  # dotted path without 'event.' prefix
    agg: str  # 'count' | 'count_distinct' | 'sum' | 'max' | 'mins_since' | 'last_value'
    window_minutes: int | None = None
    include_current: bool = False
    target_field: str | None = None  # dotted path without 'event.' prefix
    filter_kind: str | None = None  # 'success_false' | 'success_true' | 'amount_gte_10000' | 'amount_lte_100' | 'first_seen_missing'
    default_value: Any = 0


OUTGOING_TYPES = ("TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY")


def _build_feature_registry() -> dict[str, FeatureSpec]:
    specs: list[FeatureSpec] = [
        # Page 11
        FeatureSpec(
            keyword="f.agents_90m",
            event_types=("MFS_CASHOUT",),
            match_key="account_id",
            agg="count_distinct",
            target_field="agent_id",
            window_minutes=90,
            include_current=True,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.bills_20m",
            event_types=("BILL_PAY",),
            match_key="account_id",
            agg="count",
            window_minutes=20,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.card_30m",
            event_types=("CARD_TXN",),
            match_key="card_id",
            agg="count",
            window_minutes=30,
            include_current=False,
            default_value=0,
        ),
        # Page 12
        FeatureSpec(
            keyword="f.card_cnt_5m",
            event_types=("CARD_TXN",),
            match_key="card_id",
            agg="count",
            window_minutes=5,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.card_count_10m",
            event_types=("CARD_TXN",),
            match_key="card_id",
            agg="count",
            window_minutes=10,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.card_max_120m",
            event_types=("CARD_TXN",),
            match_key="card_id",
            agg="max",
            target_field="amount",
            window_minutes=120,
            include_current=True,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.card_max_30m",
            event_types=("CARD_TXN",),
            match_key="card_id",
            agg="max",
            target_field="amount",
            window_minutes=30,
            include_current=False,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.card_txn_15m",
            event_types=("CARD_TXN",),
            match_key="card_id",
            agg="count",
            window_minutes=15,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.cash_count_60m",
            event_types=("MFS_CASHOUT",),
            match_key="customer.id",
            agg="count",
            window_minutes=60,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.cash_max_45m",
            event_types=("MFS_CASHOUT",),
            match_key="account_id",
            agg="max",
            target_field="amount",
            window_minutes=45,
            include_current=False,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.cashouts_10m",
            event_types=("MFS_CASHOUT",),
            match_key="account_id",
            agg="count",
            window_minutes=10,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.cp_senders_30m",
            event_types=("TRANSFER",),
            match_key="counterparty.account_id",
            agg="count_distinct",
            target_field="account_id",
            window_minutes=30,
            include_current=True,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.cust_amt_60m",
            event_types=("TRANSFER", "LOGIN"),
            match_key="customer.id",
            agg="sum",
            target_field="amount",
            window_minutes=60,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.dev_big_60m",
            event_types=("TRANSFER", "MFS_CASHOUT"),
            match_key="device_id",
            agg="count",
            filter_kind="amount_gte_10000",
            window_minutes=60,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.dev_fail_30m",
            event_types=("LOGIN",),
            match_key="device_id",
            agg="count",
            filter_kind="success_false",
            window_minutes=30,
            include_current=False,
            default_value=0,
        ),
        # Page 13
        FeatureSpec(
            keyword="f.dev_people_60m",
            event_types=("LOGIN", "TRANSFER"),
            match_key="device_id",
            agg="count_distinct",
            target_field="customer.id",
            window_minutes=60,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.devices_60m",
            event_types=("LOGIN",),
            match_key="customer.id",
            agg="count_distinct",
            target_field="device_id",
            window_minutes=60,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.failed_25m",
            event_types=("LOGIN",),
            match_key="customer.id",
            agg="count",
            filter_kind="success_false",
            window_minutes=25,
            include_current=False,
            default_value=0,
        ),
        # Parameterized: f.failed_logins_{N}m for N in (20, 30, 45, 60)
        *[
            FeatureSpec(
                keyword=f"f.failed_logins_{n}m",
                event_types=("LOGIN",),
                match_key="customer.id",
                agg="count",
                filter_kind="success_false",
                window_minutes=n,
                include_current=False,
                default_value=0,
            )
            for n in (20, 30, 45, 60)
        ],
        FeatureSpec(
            keyword="f.last_memo",
            event_types=("TRANSFER",),
            match_key="account_id",
            agg="last_value",
            target_field="memo",
            window_minutes=None,
            include_current=False,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.last_out_memo",
            event_types=("TRANSFER", "MFS_CASHOUT"),
            match_key="account_id",
            agg="last_value",
            target_field="memo",
            window_minutes=None,
            include_current=False,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.last_reset_method",
            event_types=("PASSWORD_RESET",),
            match_key="customer.id",
            agg="last_value",
            target_field="method",
            window_minutes=None,
            include_current=False,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.mins_since_device_change",
            event_types=("DEVICE_CHANGE",),
            match_key="customer.id",
            agg="mins_since",
            window_minutes=None,
            include_current=False,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.mins_since_fail",
            event_types=("LOGIN",),
            match_key="customer.id",
            agg="mins_since",
            filter_kind="success_false",
            window_minutes=None,
            include_current=False,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.mins_since_login",
            event_types=("LOGIN",),
            match_key="customer.id",
            agg="mins_since",
            filter_kind="success_true",
            window_minutes=None,
            include_current=False,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.mins_since_out",
            event_types=OUTGOING_TYPES,
            match_key="account_id",
            agg="mins_since",
            window_minutes=None,
            include_current=False,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.mins_since_reset",
            event_types=("PASSWORD_RESET",),
            match_key="customer.id",
            agg="mins_since",
            window_minutes=None,
            include_current=False,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.mins_since_sim_swap",
            event_types=("SIM_SWAP",),
            match_key="customer.id",
            agg="mins_since",
            window_minutes=None,
            include_current=False,
            default_value=None,
        ),
        # Page 14
        FeatureSpec(
            keyword="f.new_device",
            event_types=("DEVICE_CHANGE",),
            match_key="customer.id",
            agg="last_value",
            target_field="new_device_id",
            window_minutes=None,
            include_current=False,
            default_value=None,
        ),
        FeatureSpec(
            keyword="f.out_cnt_60m",
            event_types=OUTGOING_TYPES,
            match_key="account_id",
            agg="count",
            window_minutes=60,
            include_current=False,
            default_value=0,
        ),
        # Parameterized: f.out_count_{N}m for N in (10, 15, 20, 25, 30)
        *[
            FeatureSpec(
                keyword=f"f.out_count_{n}m",
                event_types=OUTGOING_TYPES,
                match_key="account_id",
                agg="count",
                window_minutes=n,
                include_current=False,
                default_value=0,
            )
            for n in (10, 15, 20, 25, 30)
        ],
        FeatureSpec(
            keyword="f.out_new_sum_90m",
            event_types=("TRANSFER",),
            match_key="account_id",
            agg="sum",
            target_field="amount",
            filter_kind="first_seen_missing",
            window_minutes=90,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.out_sum_30m_inc",
            event_types=OUTGOING_TYPES,
            match_key="account_id",
            agg="sum",
            target_field="amount",
            window_minutes=30,
            include_current=True,
            default_value=0,
        ),
        # Parameterized: f.out_sum_{N}m for N in (15, 30, 60, 90)
        *[
            FeatureSpec(
                keyword=f"f.out_sum_{n}m",
                event_types=OUTGOING_TYPES,
                match_key="account_id",
                agg="sum",
                target_field="amount",
                window_minutes=n,
                include_current=False,
                default_value=0,
            )
            for n in (15, 30, 60, 90)
        ],
        FeatureSpec(
            keyword="f.payers_60m",
            event_types=("TRANSFER",),
            match_key="counterparty.account_id",
            agg="count_distinct",
            target_field="account_id",
            window_minutes=60,
            include_current=False,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.senders_15m",
            event_types=("TRANSFER",),
            match_key="counterparty.account_id",
            agg="count_distinct",
            target_field="account_id",
            window_minutes=15,
            include_current=True,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.senders_to_cp_60m",
            event_types=("TRANSFER",),
            match_key="counterparty.account_id",
            agg="count_distinct",
            target_field="account_id",
            window_minutes=60,
            include_current=True,
            default_value=0,
        ),
        FeatureSpec(
            keyword="f.small_card_10m",
            event_types=("CARD_TXN",),
            match_key="card_id",
            agg="count",
            filter_kind="amount_lte_100",
            window_minutes=10,
            include_current=False,
            default_value=0,
        ),
        # Page 15
        FeatureSpec(
            keyword="f.tr_max_60m",
            event_types=("TRANSFER",),
            match_key="account_id",
            agg="max",
            target_field="amount",
            window_minutes=60,
            include_current=False,
            default_value=None,
        ),
    ]
    return {spec.keyword: spec for spec in specs}


FEATURE_REGISTRY: dict[str, FeatureSpec] = _build_feature_registry()
ALL_FEATURE_KEYWORDS: frozenset[str] = frozenset(FEATURE_REGISTRY.keys())
