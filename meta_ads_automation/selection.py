"""Pure winner-selection logic: batching variants and picking CTR winners.

Kept free of MCP/SQLite so it can be unit tested in isolation and reused
across phases (phase 1 batches headlines, phase 2 batches creatives, phase 3
batches audiences -- the batch-then-compare-CTR shape is the same).
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import groupby

from .models import AdWithMetrics


def chunk(items: list, size: int) -> list[list]:
    """Split items into consecutive groups of at most `size`."""
    if size <= 0:
        raise ValueError("size must be positive")
    return [items[i : i + size] for i in range(0, len(items), size)]


@dataclass
class BatchResult:
    batch_index: int
    ready: bool
    winners: list[AdWithMetrics]
    losers: list[AdWithMetrics]
    pending: list[AdWithMetrics]


@dataclass
class EvaluationResult:
    batches: list[BatchResult]
    overall_winner: AdWithMetrics | None

    @property
    def all_ready(self) -> bool:
        return bool(self.batches) and all(b.ready for b in self.batches)

    @property
    def to_disable(self) -> list[AdWithMetrics]:
        return [ad for b in self.batches for ad in b.losers]

    @property
    def batch_winners(self) -> list[AdWithMetrics]:
        return [ad for b in self.batches for ad in b.winners]


def _ctr(ad: AdWithMetrics) -> float:
    return ad.ctr


def evaluate_batches(
    ads: list[AdWithMetrics],
    *,
    min_impressions: int,
    winners_per_batch: int = 1,
) -> EvaluationResult:
    """Evaluate each batch (ad set) independently.

    A batch is only "ready" once every ad in it has reached
    `min_impressions`, so the CTR comparison is apples-to-apples. Once
    ready, the top `winners_per_batch` ads by CTR survive; the rest are
    flagged for disabling. The overall winner is the highest-CTR ad among
    all batch winners, once every batch is ready.
    """
    batches: list[BatchResult] = []
    ordered = sorted(ads, key=lambda a: a.batch_index)
    for batch_index, group in groupby(ordered, key=lambda a: a.batch_index):
        batch_ads = list(group)
        ready = all(a.impressions >= min_impressions for a in batch_ads)
        if not ready:
            batches.append(
                BatchResult(batch_index=batch_index, ready=False, winners=[], losers=[], pending=batch_ads)
            )
            continue
        ranked = sorted(batch_ads, key=_ctr, reverse=True)
        winners = ranked[:winners_per_batch]
        losers = ranked[winners_per_batch:]
        batches.append(
            BatchResult(batch_index=batch_index, ready=True, winners=winners, losers=losers, pending=[])
        )

    overall_winner = None
    if batches and all(b.ready for b in batches):
        all_winners = [ad for b in batches for ad in b.winners]
        if all_winners:
            overall_winner = max(all_winners, key=_ctr)

    return EvaluationResult(batches=batches, overall_winner=overall_winner)
