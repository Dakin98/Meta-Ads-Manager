"""Shared helpers used by every phase module."""

from __future__ import annotations

from ..config import PHASE_OBJECTIVES, PHASE_OPTIMIZATION_GOALS, Settings
from ..mcp_client import MetaAdsMCPClient
from ..selection import EvaluationResult
from ..state import Store

PHASE_NAMES = {
    1: "Message Testing",
    2: "Creative Testing",
    3: "Audience Testing",
    4: "Scaling",
}


def campaign_name(product_key: str, phase_number: int, run_label: str | None = None) -> str:
    base = f"{product_key} | P{phase_number} {PHASE_NAMES[phase_number]}"
    return f"{base} | {run_label}" if run_label else base


def objective_for(phase_number: int) -> str:
    return PHASE_OBJECTIVES[phase_number]


def optimization_goal_for(phase_number: int) -> str:
    return PHASE_OPTIMIZATION_GOALS[phase_number]


def promoted_object_for(phase_number: int, settings: Settings) -> dict | None:
    """Sales-objective ad sets (phases 2-4) must be tied to a pixel + a
    conversion event so Meta knows what "sale" means."""
    if objective_for(phase_number) != "OUTCOME_SALES":
        return None
    if not settings.pixel_id:
        raise ValueError(
            "META_PIXEL_ID is not configured but this phase optimizes for Sales. "
            "Set META_PIXEL_ID in your .env."
        )
    return {"pixel_id": settings.pixel_id, "custom_event_type": "PURCHASE"}


class PhaseContext:
    """Bundles the collaborators every phase function needs."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.mcp = MetaAdsMCPClient(settings)
        self.store = Store(settings.db_path)

    def close(self) -> None:
        self.store.close()

    def __enter__(self) -> "PhaseContext":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def apply_evaluation(ctx: PhaseContext, phase_id: int, result: EvaluationResult) -> None:
    """Push a selection.EvaluationResult back out to Meta (pause losers) and
    into local state (mark status/winner flags)."""
    for ad in result.to_disable:
        ctx.mcp.update_ad(ad_id=ad.ad.meta_ad_id, status="PAUSED")
        ctx.store.set_ad_status(ad.ad.id, status="PAUSED")

    if result.overall_winner is not None:
        ctx.store.set_ad_status(result.overall_winner.ad.id, status="ACTIVE", is_winner=True)
        ctx.store.set_phase_status(phase_id, "evaluated")
