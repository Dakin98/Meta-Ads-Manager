"""Environment-driven configuration for the automation tool."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(
            f"Missing required environment variable {name!r}. "
            f"Copy .env.example to .env and fill it in."
        )
    return value


def _act_id(raw: str) -> str:
    """Meta's Graph API expects account ids prefixed with 'act_'."""
    return raw if raw.startswith("act_") else f"act_{raw}"


@dataclass(frozen=True)
class PhaseThresholds:
    """Tunable rules for how/when a phase's test resolves into a winner."""

    # Phase 1 (message testing): number of headline/text variants grouped
    # into a single ad set per test batch.
    message_batch_size: int = 5

    # Minimum impressions an ad must accrue before it is eligible for
    # winner/loser evaluation. Applies to phase 1 (and reused as a sane
    # default for phases 2-3 unless overridden).
    min_impressions: int = 2000

    # How many top-CTR ads survive per batch when a batch is evaluated.
    winners_per_batch: int = 1


@dataclass(frozen=True)
class Settings:
    mcp_url: str
    pipeboard_token: str
    ad_account_id: str
    page_id: str
    pixel_id: str | None
    db_path: str
    thresholds: PhaseThresholds = field(default_factory=PhaseThresholds)

    @property
    def authenticated_mcp_url(self) -> str:
        separator = "&" if "?" in self.mcp_url else "?"
        return f"{self.mcp_url}{separator}token={self.pipeboard_token}"


def load_settings() -> Settings:
    return Settings(
        mcp_url=os.environ.get("META_ADS_MCP_URL", "https://meta-ads.mcp.pipeboard.co/"),
        pipeboard_token=_require("PIPEBOARD_TOKEN"),
        ad_account_id=_act_id(_require("META_AD_ACCOUNT_ID")),
        page_id=_require("META_PAGE_ID"),
        pixel_id=os.environ.get("META_PIXEL_ID"),
        db_path=os.environ.get("META_ADS_DB_PATH", "meta_ads_automation.sqlite3"),
        thresholds=PhaseThresholds(
            message_batch_size=int(os.environ.get("PHASE1_BATCH_SIZE", "5")),
            min_impressions=int(os.environ.get("PHASE1_MIN_IMPRESSIONS", "2000")),
            winners_per_batch=int(os.environ.get("PHASE1_WINNERS_PER_BATCH", "1")),
        ),
    )


# Objectives are fixed per phase per the product's testing methodology:
# Phase 1 (message testing) optimizes for cheap, fast signal -> Traffic.
# Phases 2-4 optimize for the metric that actually matters -> Sales.
PHASE_OBJECTIVES = {
    1: "OUTCOME_TRAFFIC",
    2: "OUTCOME_SALES",
    3: "OUTCOME_SALES",
    4: "OUTCOME_SALES",
}

PHASE_OPTIMIZATION_GOALS = {
    1: "LINK_CLICKS",
    2: "OFFSITE_CONVERSIONS",
    3: "OFFSITE_CONVERSIONS",
    4: "OFFSITE_CONVERSIONS",
}
