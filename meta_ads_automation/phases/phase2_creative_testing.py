"""Phase 2 - Creative Testing.

Takes the winning headline/message from phase 1 and holds it fixed while
testing multiple visual creatives (images). Same batch-of-N / CTR-winner
mechanics as phase 1, just objective=Sales and the variant axis is the
image instead of the headline.
"""

from __future__ import annotations

from .. import selection
from ..models import Phase
from .base import apply_evaluation, campaign_name, objective_for, optimization_goal_for, PhaseContext, promoted_object_for


def create(
    ctx: PhaseContext,
    *,
    parent_phase_id: int,
    image_hashes: list[str],
    targeting: dict,
    daily_budget_per_adset: str,
    run_label: str | None = None,
) -> Phase:
    if len(image_hashes) < 2:
        raise ValueError("Need at least 2 creative variants to test.")

    parent = ctx.store.get_phase(parent_phase_id)
    if parent.phase_number != 1:
        raise ValueError(f"Phase {parent_phase_id} is not a phase-1 (message testing) run.")
    winners = ctx.store.winners(parent_phase_id)
    if not winners:
        raise ValueError(
            f"Phase {parent_phase_id} has no winner yet. Run `evaluate` on it until a winner is flagged."
        )
    winning_message = winners[0].creative_meta

    settings = ctx.settings
    campaign = ctx.mcp.create_campaign(
        name=campaign_name(parent.product_key, 2, run_label),
        objective=objective_for(2),
        status="PAUSED",
    )
    campaign_id = campaign["id"]

    phase = ctx.store.create_phase(
        phase_number=2,
        product_key=parent.product_key,
        meta_campaign_id=campaign_id,
        parent_phase_id=parent_phase_id,
    )

    promoted_object = promoted_object_for(2, settings)
    batches = selection.chunk(image_hashes, settings.thresholds.message_batch_size)
    for batch_index, batch_images in enumerate(batches):
        adset = ctx.mcp.create_adset(
            campaign_id=campaign_id,
            name=f"{campaign_name(parent.product_key, 2, run_label)} | Batch {batch_index + 1}",
            targeting=targeting,
            optimization_goal=optimization_goal_for(2),
            daily_budget=daily_budget_per_adset,
            status="PAUSED",
            promoted_object=promoted_object,
        )
        adset_row = ctx.store.add_adset(
            phase_id=phase.id, meta_adset_id=adset["id"], batch_index=batch_index
        )

        for image_hash in batch_images:
            creative = ctx.mcp.create_ad_creative(
                name=f"{parent.product_key} P2 - {image_hash[:12]}",
                image_hash=image_hash,
                link_url=winning_message["link_url"],
                message=winning_message["message"],
                headline=winning_message["headline"],
            )
            ad = ctx.mcp.create_ad(
                name=f"{parent.product_key} P2 - {image_hash[:12]}",
                adset_id=adset["id"],
                creative_id=creative["id"],
                status="PAUSED",
            )
            ctx.store.add_ad(
                adset_id=adset_row.id,
                meta_ad_id=ad["id"],
                meta_creative_id=creative["id"],
                variant_label=image_hash,
                creative_meta={**winning_message, "image_hash": image_hash},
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
