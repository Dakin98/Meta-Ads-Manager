"""Phase 4 - Scaling.

Deliberately not implemented yet: the budget/CBO ramp-up rules for this
phase weren't defined when phases 1-3 were built (see project discussion).
This stub exists so `winning_ad_for` can already be wired up once the real
scaling logic is specified, without every other phase needing changes.
"""

from __future__ import annotations

from ..models import Ad
from .base import PhaseContext


def winning_ad_for(ctx: PhaseContext, phase3_id: int) -> Ad:
    """Look up the audience-testing winner that a future scaling campaign
    would be built from -- i.e. everything phase 4 needs is already sitting
    in state, waiting on the scaling rules to be defined."""
    parent = ctx.store.get_phase(phase3_id)
    if parent.phase_number != 3:
        raise ValueError(f"Phase {phase3_id} is not a phase-3 (audience testing) run.")
    winners = ctx.store.winners(phase3_id)
    if not winners:
        raise ValueError(
            f"Phase {phase3_id} has no winner yet. Run `evaluate` on it until a winner is flagged."
        )
    return winners[0]


def create(ctx: PhaseContext, *, parent_phase_id: int, **kwargs) -> None:
    raise NotImplementedError(
        "Phase 4 (Scaling) budget/CBO rules haven't been defined yet. "
        "winning_ad_for() already resolves the phase-3 winner ad "
        f"(campaign_id={ctx.store.get_phase(parent_phase_id).meta_campaign_id!r}); "
        "implement the scaling campaign structure here once the rules are decided."
    )
