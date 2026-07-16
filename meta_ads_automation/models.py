"""Dataclasses mirroring the rows persisted by state.Store."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Phase:
    id: int
    phase_number: int
    product_key: str
    meta_campaign_id: str
    status: str  # created | testing | evaluated | completed
    parent_phase_id: int | None
    created_at: str


@dataclass
class AdSet:
    id: int
    phase_id: int
    meta_adset_id: str
    batch_index: int
    status: str


@dataclass
class Ad:
    id: int
    adset_id: int
    meta_ad_id: str
    meta_creative_id: str
    variant_label: str
    status: str
    is_winner: bool
    creative_meta: dict


@dataclass
class Metric:
    ad_id: int
    impressions: int
    clicks: int
    ctr: float
    spend: float
    fetched_at: str


@dataclass
class AdWithMetrics:
    """Convenience view joining an Ad, its AdSet's batch, and latest metrics."""

    ad: Ad
    batch_index: int
    impressions: int
    clicks: int
    ctr: float
    spend: float
