"""Phase 1 - Message Testing.

One proven creative (image), fixed body copy, N headline variants. Variants
are grouped into ad sets of `message_batch_size` (default 5) so each batch
gets a clean, apples-to-apples CTR comparison. Once every ad in a batch has
reached `min_impressions`, the losers are paused and the single highest-CTR
ad across all batches is flagged as the phase winner.
"""

from __future__ import annotations

from .. import selection
from ..models import Phase
from .base import apply_evaluation, campaign_name, objective_for, optimization_goal_for, PhaseContext


def create(
    ctx: PhaseContext,
    *,
    product_key: str,
    image_hash: str,
    link_url: str,
    message: str,
    headlines: list[str],
    targeting: dict,
    daily_budget_per_adset: str,
    run_label: str | None = None,
) -> Phase:
    if len(headlines) < 2:
        raise ValueError("Need at least 2 headline variants to test.")

    settings = ctx.settings
    campaign = ctx.mcp.create_campaign(
        name=campaign_name(product_key, 1, run_label),
        objective=objective_for(1),
        status="PAUSED",
    )
    campaign_id = campaign["id"]

    phase = ctx.store.create_phase(
        phase_number=1,
        product_key=product_key,
        meta_campaign_id=campaign_id,
    )

    batches = selection.chunk(headlines, settings.thresholds.message_batch_size)
    for batch_index, batch_headlines in enumerate(batches):
        adset = ctx.mcp.create_adset(
            campaign_id=campaign_id,
            name=f"{campaign_name(product_key, 1, run_label)} | Batch {batch_index + 1}",
            targeting=targeting,
            optimization_goal=optimization_goal_for(1),
            daily_budget=daily_budget_per_adset,
            status="PAUSED",
        )
        adset_row = ctx.store.add_adset(
            phase_id=phase.id, meta_adset_id=adset["id"], batch_index=batch_index
        )

        for headline in batch_headlines:
            creative = ctx.mcp.create_ad_creative(
                name=f"{product_key} P1 - {headline[:40]}",
                image_hash=image_hash,
                link_url=link_url,
                message=message,
                headline=headline,
            )
            ad = ctx.mcp.create_ad(
                name=f"{product_key} P1 - {headline[:40]}",
                adset_id=adset["id"],
                creative_id=creative["id"],
                status="PAUSED",
            )
            ctx.store.add_ad(
                adset_id=adset_row.id,
                meta_ad_id=ad["id"],
                meta_creative_id=creative["id"],
                variant_label=headline,
                creative_meta={
                    "headline": headline,
                    "message": message,
                    "link_url": link_url,
                    "image_hash": image_hash,
                },
            )

    ctx.store.set_phase_status(phase.id, "testing")
    return phase


def evaluate(ctx: PhaseContext, phase_id: int) -> selection.EvaluationResult:
    """Pull fresh insights, pause losing ads once each batch has enough data,
    and flag the overall winner once every batch is resolved."""
    ads = ctx.store.ads_with_latest_metrics(phase_id)
    for row in ads:
        insights = ctx.mcp.get_insights(object_id=row.ad.meta_ad_id, level="ad")
        impressions, clicks, ctr, spend = _summarize(insights)
        ctx.store.record_metric(ad_id=row.ad.id, impressions=impressions, clicks=clicks, ctr=ctr, spend=spend)

    # re-read with the metrics we just recorded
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
