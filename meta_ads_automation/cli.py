"""CLI entrypoint: `meta-ads <phase> <create|evaluate|status>`."""

from __future__ import annotations

import json

import click

from .config import load_settings
from .phases import phase1_message_testing, phase2_creative_testing, phase3_audience_testing, phase4_scaling
from .phases.base import PhaseContext
from .selection import EvaluationResult


def _load_json(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _print_phase(phase) -> None:
    click.echo(
        f"Phase {phase.id}: product={phase.product_key!r} phase_number={phase.phase_number} "
        f"status={phase.status} meta_campaign_id={phase.meta_campaign_id}"
    )


def _print_evaluation(result: EvaluationResult) -> None:
    for batch in result.batches:
        state = "ready" if batch.ready else "pending (waiting for impressions)"
        click.echo(f"  batch {batch.batch_index}: {state}")
        for ad in batch.winners:
            click.echo(f"    WINNER  {ad.ad.variant_label!r} ctr={ad.ctr:.2f}% impressions={ad.impressions}")
        for ad in batch.losers:
            click.echo(f"    paused  {ad.ad.variant_label!r} ctr={ad.ctr:.2f}% impressions={ad.impressions}")
        for ad in batch.pending:
            click.echo(f"    pending {ad.ad.variant_label!r} ctr={ad.ctr:.2f}% impressions={ad.impressions}")
    if result.overall_winner:
        click.echo(
            f"\nOverall winner: {result.overall_winner.ad.variant_label!r} "
            f"(ctr={result.overall_winner.ctr:.2f}%)"
        )
    else:
        click.echo("\nNo overall winner yet -- some batches are still pending.")


@click.group()
@click.pass_context
def cli(ctx: click.Context) -> None:
    """Automate Meta Ads campaigns across message/creative/audience testing phases."""
    ctx.obj = PhaseContext(load_settings())


@cli.result_callback()
@click.pass_context
def _close(ctx: click.Context, result, **kwargs) -> None:
    ctx.obj.close()


# -- phase 1: message testing --------------------------------------------


@cli.group("phase1")
def phase1_group() -> None:
    """Message testing: same creative, different headlines."""


@phase1_group.command("create")
@click.option("--product-key", required=True)
@click.option("--image-hash", required=True, help="Meta image hash of the proven creative.")
@click.option("--link-url", required=True)
@click.option("--message", required=True, help="Body copy, held constant across headline variants.")
@click.option("--headlines-file", required=True, type=click.Path(exists=True), help="JSON array of headline strings.")
@click.option("--targeting-file", required=True, type=click.Path(exists=True), help="JSON targeting spec.")
@click.option("--daily-budget", required=True, help="Per-ad-set daily budget, in account currency minor units (e.g. cents).")
@click.option("--run-label", default=None)
@click.pass_context
def phase1_create(ctx, product_key, image_hash, link_url, message, headlines_file, targeting_file, daily_budget, run_label):
    phase = phase1_message_testing.create(
        ctx.obj,
        product_key=product_key,
        image_hash=image_hash,
        link_url=link_url,
        message=message,
        headlines=_load_json(headlines_file),
        targeting=_load_json(targeting_file),
        daily_budget_per_adset=daily_budget,
        run_label=run_label,
    )
    _print_phase(phase)


@phase1_group.command("evaluate")
@click.argument("phase_id", type=int)
@click.pass_context
def phase1_evaluate(ctx, phase_id):
    result = phase1_message_testing.evaluate(ctx.obj, phase_id)
    _print_evaluation(result)


# -- phase 2: creative testing --------------------------------------------


@cli.group("phase2")
def phase2_group() -> None:
    """Creative testing: winning message fixed, different images."""


@phase2_group.command("create")
@click.option("--parent-phase-id", required=True, type=int, help="A phase-1 run id that already has a winner.")
@click.option("--image-hashes-file", required=True, type=click.Path(exists=True), help="JSON array of Meta image hashes.")
@click.option("--targeting-file", required=True, type=click.Path(exists=True))
@click.option("--daily-budget", required=True)
@click.option("--run-label", default=None)
@click.pass_context
def phase2_create(ctx, parent_phase_id, image_hashes_file, targeting_file, daily_budget, run_label):
    phase = phase2_creative_testing.create(
        ctx.obj,
        parent_phase_id=parent_phase_id,
        image_hashes=_load_json(image_hashes_file),
        targeting=_load_json(targeting_file),
        daily_budget_per_adset=daily_budget,
        run_label=run_label,
    )
    _print_phase(phase)


@phase2_group.command("evaluate")
@click.argument("phase_id", type=int)
@click.pass_context
def phase2_evaluate(ctx, phase_id):
    result = phase2_creative_testing.evaluate(ctx.obj, phase_id)
    _print_evaluation(result)


# -- phase 3: audience testing --------------------------------------------


@cli.group("phase3")
def phase3_group() -> None:
    """Audience testing: winning creative+message fixed, different audiences."""


@phase3_group.command("create")
@click.option("--parent-phase-id", required=True, type=int, help="A phase-2 run id that already has a winner.")
@click.option(
    "--audiences-file",
    required=True,
    type=click.Path(exists=True),
    help='JSON array of {"label": str, "targeting": dict}.',
)
@click.option("--daily-budget", required=True)
@click.option("--run-label", default=None)
@click.pass_context
def phase3_create(ctx, parent_phase_id, audiences_file, daily_budget, run_label):
    phase = phase3_audience_testing.create(
        ctx.obj,
        parent_phase_id=parent_phase_id,
        audiences=_load_json(audiences_file),
        daily_budget_per_adset=daily_budget,
        run_label=run_label,
    )
    _print_phase(phase)


@phase3_group.command("evaluate")
@click.argument("phase_id", type=int)
@click.pass_context
def phase3_evaluate(ctx, phase_id):
    result = phase3_audience_testing.evaluate(ctx.obj, phase_id)
    _print_evaluation(result)


# -- phase 4: scaling (stub) ----------------------------------------------


@cli.group("phase4")
def phase4_group() -> None:
    """Scaling: not implemented yet -- rules weren't defined."""


@phase4_group.command("create")
@click.option("--parent-phase-id", required=True, type=int, help="A phase-3 run id that already has a winner.")
@click.pass_context
def phase4_create(ctx, parent_phase_id):
    try:
        phase4_scaling.create(ctx.obj, parent_phase_id=parent_phase_id)
    except NotImplementedError as exc:
        raise click.ClickException(str(exc))


# -- misc -------------------------------------------------------------------


@cli.command("upload-image")
@click.option("--path", required=True, type=click.Path(exists=True))
@click.option("--name", required=True)
@click.pass_context
def upload_image(ctx, path, name):
    """Upload a local image and print back its Meta image_hash for use in phase1/phase2 create."""
    result = ctx.obj.mcp.upload_ad_image(image_path=path, name=name)
    click.echo(json.dumps(result, indent=2))


@cli.command("status")
@click.argument("phase_id", type=int)
@click.pass_context
def status(ctx, phase_id):
    phase = ctx.obj.store.get_phase(phase_id)
    _print_phase(phase)
    for row in ctx.obj.store.ads_with_latest_metrics(phase_id):
        marker = "WINNER" if row.ad.is_winner else row.ad.status
        click.echo(
            f"  [{marker:8}] batch={row.batch_index} {row.ad.variant_label!r} "
            f"impressions={row.impressions} clicks={row.clicks} ctr={row.ctr:.2f}%"
        )


if __name__ == "__main__":
    cli()
