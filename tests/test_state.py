import pytest

from meta_ads_automation.state import Store


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "test.sqlite3"))
    yield s
    s.close()


def test_create_and_fetch_phase(store):
    phase = store.create_phase(phase_number=1, product_key="acme", meta_campaign_id="c1")
    assert phase.status == "created"
    fetched = store.get_phase(phase.id)
    assert fetched.product_key == "acme"
    assert fetched.meta_campaign_id == "c1"


def test_latest_phase_returns_most_recent(store):
    store.create_phase(phase_number=1, product_key="acme", meta_campaign_id="c1")
    second = store.create_phase(phase_number=1, product_key="acme", meta_campaign_id="c2")
    latest = store.latest_phase("acme", 1)
    assert latest.id == second.id


def test_add_adset_and_ad_round_trip_creative_meta(store):
    phase = store.create_phase(phase_number=1, product_key="acme", meta_campaign_id="c1")
    adset = store.add_adset(phase_id=phase.id, meta_adset_id="as1", batch_index=0)
    ad = store.add_ad(
        adset_id=adset.id,
        meta_ad_id="ad1",
        meta_creative_id="cr1",
        variant_label="Save 20%",
        creative_meta={"headline": "Save 20%", "message": "body", "link_url": "https://x", "image_hash": "h1"},
    )
    assert ad.creative_meta["headline"] == "Save 20%"
    assert ad.is_winner is False


def test_record_metric_and_ads_with_latest_metrics(store):
    phase = store.create_phase(phase_number=1, product_key="acme", meta_campaign_id="c1")
    adset = store.add_adset(phase_id=phase.id, meta_adset_id="as1", batch_index=2)
    ad = store.add_ad(adset_id=adset.id, meta_ad_id="ad1", meta_creative_id="cr1", variant_label="v1")

    store.record_metric(ad_id=ad.id, impressions=1000, clicks=10, ctr=1.0, spend=5.0)
    store.record_metric(ad_id=ad.id, impressions=2500, clicks=50, ctr=2.0, spend=12.5)  # newer

    rows = store.ads_with_latest_metrics(phase.id)
    assert len(rows) == 1
    assert rows[0].impressions == 2500
    assert rows[0].ctr == 2.0
    assert rows[0].batch_index == 2


def test_set_ad_status_marks_winner(store):
    phase = store.create_phase(phase_number=1, product_key="acme", meta_campaign_id="c1")
    adset = store.add_adset(phase_id=phase.id, meta_adset_id="as1", batch_index=0)
    ad = store.add_ad(adset_id=adset.id, meta_ad_id="ad1", meta_creative_id="cr1", variant_label="v1")

    store.set_ad_status(ad.id, status="ACTIVE", is_winner=True)

    winners = store.winners(phase.id)
    assert len(winners) == 1
    assert winners[0].id == ad.id
    assert winners[0].is_winner is True


def test_set_phase_status(store):
    phase = store.create_phase(phase_number=1, product_key="acme", meta_campaign_id="c1")
    store.set_phase_status(phase.id, "evaluated")
    assert store.get_phase(phase.id).status == "evaluated"


def test_get_phase_missing_raises(store):
    with pytest.raises(KeyError):
        store.get_phase(9999)
