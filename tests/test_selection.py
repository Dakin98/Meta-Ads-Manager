from meta_ads_automation.models import Ad, AdWithMetrics
from meta_ads_automation.selection import chunk, evaluate_batches


def _ad(id_, batch_index, impressions, clicks, ctr, label=None) -> AdWithMetrics:
    return AdWithMetrics(
        ad=Ad(
            id=id_,
            adset_id=batch_index,
            meta_ad_id=f"meta-{id_}",
            meta_creative_id=f"creative-{id_}",
            variant_label=label or f"variant-{id_}",
            status="ACTIVE",
            is_winner=False,
            creative_meta={},
        ),
        batch_index=batch_index,
        impressions=impressions,
        clicks=clicks,
        ctr=ctr,
        spend=0.0,
    )


def test_chunk_splits_into_groups_of_size():
    assert chunk([1, 2, 3, 4, 5, 6, 7], 5) == [[1, 2, 3, 4, 5], [6, 7]]


def test_chunk_exact_multiple():
    assert chunk([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]


def test_chunk_rejects_non_positive_size():
    try:
        chunk([1], 0)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_batch_pending_until_all_ads_hit_threshold():
    ads = [
        _ad(1, batch_index=0, impressions=2500, clicks=50, ctr=2.0),
        _ad(2, batch_index=0, impressions=1000, clicks=10, ctr=1.0),  # under threshold
    ]
    result = evaluate_batches(ads, min_impressions=2000)
    assert result.batches[0].ready is False
    assert result.batches[0].winners == []
    assert result.batches[0].losers == []
    assert result.overall_winner is None


def test_batch_ready_promotes_highest_ctr_and_pauses_rest():
    ads = [
        _ad(1, batch_index=0, impressions=2500, clicks=50, ctr=2.0, label="low"),
        _ad(2, batch_index=0, impressions=2200, clicks=110, ctr=5.0, label="high"),
        _ad(3, batch_index=0, impressions=2100, clicks=63, ctr=3.0, label="mid"),
    ]
    result = evaluate_batches(ads, min_impressions=2000, winners_per_batch=1)
    batch = result.batches[0]
    assert batch.ready is True
    assert [a.ad.variant_label for a in batch.winners] == ["high"]
    assert {a.ad.variant_label for a in batch.losers} == {"low", "mid"}
    assert result.overall_winner.ad.variant_label == "high"


def test_overall_winner_is_best_across_multiple_ready_batches():
    ads = [
        _ad(1, batch_index=0, impressions=2500, clicks=50, ctr=2.0, label="batch0-a"),
        _ad(2, batch_index=0, impressions=2500, clicks=25, ctr=1.0, label="batch0-b"),
        _ad(3, batch_index=1, impressions=2500, clicks=150, ctr=6.0, label="batch1-a"),
        _ad(4, batch_index=1, impressions=2500, clicks=50, ctr=2.0, label="batch1-b"),
    ]
    result = evaluate_batches(ads, min_impressions=2000, winners_per_batch=1)
    assert result.all_ready is True
    assert result.overall_winner.ad.variant_label == "batch1-a"
    assert {a.ad.variant_label for a in result.batch_winners} == {"batch0-a", "batch1-a"}
    assert {a.ad.variant_label for a in result.to_disable} == {"batch0-b", "batch1-b"}


def test_no_overall_winner_while_any_batch_still_pending():
    ads = [
        _ad(1, batch_index=0, impressions=2500, clicks=50, ctr=2.0),
        _ad(2, batch_index=0, impressions=2500, clicks=25, ctr=1.0),
        _ad(3, batch_index=1, impressions=500, clicks=5, ctr=1.0),  # not enough impressions
    ]
    result = evaluate_batches(ads, min_impressions=2000)
    assert result.all_ready is False
    assert result.overall_winner is None
    # batch 0 already resolved its own winner/loser even though batch 1 is still pending
    assert result.batches[0].winners[0].ad.id == 1


def test_winners_per_batch_greater_than_one():
    ads = [
        _ad(1, batch_index=0, impressions=2000, clicks=80, ctr=4.0, label="a"),
        _ad(2, batch_index=0, impressions=2000, clicks=60, ctr=3.0, label="b"),
        _ad(3, batch_index=0, impressions=2000, clicks=20, ctr=1.0, label="c"),
    ]
    result = evaluate_batches(ads, min_impressions=2000, winners_per_batch=2)
    assert {a.ad.variant_label for a in result.batches[0].winners} == {"a", "b"}
    assert [a.ad.variant_label for a in result.batches[0].losers] == ["c"]
