"""Phase 3 - Audience Testing.

Takes the winning creative+message from phase 2 and holds it fixed while
testing multiple audiences. Each audience gets its own ad set (one ad each,
running the same winning ad); all audiences are compared as a single batch
once they've all reached the impressions threshold, and the highest-CTR
audience wins.
"""

from __future__ import annotations

from .. import selection
from ..models import Phase
from .base import apply_evaluation, campaign_name, objective_for, optimization_goal_for, PhaseContext, promoted_object_for


def create(
    ctx: PhaseContext,
    *,
    parent_phase_id: int,
    audiences: list[dict],
    daily_budget_per_adset: str,
    run_label: str | None = None,
) -> Phase:
    """`audiences` is a list of {"label": str, "targeting": dict} entries."""
    if len(audiences) < 2:
        raise ValueError("Need at least 2 audiences to test.")

    parent = ctx.store.get_phase(parent_phase_id)
    if parent.phase_number != 2:
        raise ValueError(f"Phase {parent_phase_id} is not a phase-2 (creative testing) run.")
    winners = ctx.store.winners(parent_phase_id)
    if not winners:
        raise ValueError(
            f"Phase {parent_phase_id} has no winner yet. Run `evaluate` on it until a winner is flagged."
        )
    winning_creative = winners[0].creative_meta

    settings = ctx.settings
    campaign = ctx.mcp.create_campaign(
        name=campaign_name(parent.product_key, 3, run_label),
        objective=objective_for(3),
        status="PAUSED",
    )
    campaign_id = campaign["id"]

    phase = ctx.store.create_phase(
        phase_number=3,
        product_key=parent.product_key,
        meta_campaign_id=campaign_id,
        parent_phase_id=parent_phase_id,
    )

    promoted_object = promoted_object_for(3, settings)
    # One shared ad creative (winner is fixed); each audience gets its own ad set/ad.
    creative = ctx.mcp.create_ad_creative(
        name=f"{parent.product_key} P3 - winner creative",
        image_hash=winning_creative["image_hash"],
        link_url=winning_creative["link_url"],
        message=winning_creative["message"],
        headline=winning_creative["headline"],
    )

    for audience in audiences:
        adset = ctx.mcp.create_adset(
            campaign_id=campaign_id,
            name=f"{campaign_name(parent.product_key, 3, run_label)} | {audience['label']}",
            targeting=audience["targeting"],
            optimization_goal=optimization_goal_for(3),
            daily_budget=daily_budget_per_adset,
            status="PAUSED",
            promoted_object=promoted_object,
        )
        adset_row = ctx.store.add_adset(phase_id=phase.id, meta_adset_id=adset["id"], batch_index=0)

        ad = ctx.mcp.create_ad(
            name=f"{parent.product_key} P3 - {audience['label']}",
            adset_id=adset["id"],
            creative_id=creative["id"],
            status="PAUSED",
        )
        ctx.store.add_ad(
            adset_id=adset_row.id,
            meta_ad_id=ad["id"],
            meta_creative_id=creative["id"],
            variant_label=audience["label"],
            creative_meta={**winning_creative, "audience_label": audience["label"], "targeting": audience["targeting"]},
        )

    ctx.store.set_phase_status(phase.id, "testing")
    return phase


def evaluate(ctx: PhaseContext, phase_id: int) -> selection.EvaluationResult:
    ads = ctx.store.ads_with_latest_metrics(phase_id)
    for row in ads:
        insights = ctx.mcp.get_insights(object_id=row.ad.meta_ad_id, level="ad")
        impressions, clicks, ctr, spend = _summarize(insights)
        ctx.store.record_metric(ad_id=row.ad.id, impressions=impressions, clicks=clicks, ctr=ctr, spend=spend)

    ads = ctx.store.ads_with_latest_metrics(phase_id)
    result = selection.evaluate_batches(
        ads,
        min_impressions=ctx.settings.thresholds.min_impressions,
        winners_per_batch=ctx.settings.thresholds.winners_per_batch,
    )
    apply_evaluation(ctx, phase_id, result)
    return result


def _summarize(insights: list[dict]) -> tuple[int, int, float, float]:
    if not insights:
        return 0, 0, 0.0, 0.0
    row = insights[0]
    impressions = int(float(row.get("impressions", 0) or 0))
    clicks = int(float(row.get("clicks", 0) or 0))
    ctr = float(row.get("ctr", 0) or 0)
    spend = float(row.get("spend", 0) or 0)
    if not ctr and impressions:
        ctr = (clicks / impressions) * 100
    return impressions, clicks, ctr, spend
