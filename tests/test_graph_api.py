from unittest.mock import Mock, patch

from meta_ads_mcp.graph_api import GraphAPIClient, GraphAPIError, _encode


def _mock_response(json_payload, status_code=200):
    resp = Mock()
    resp.status_code = status_code
    resp.content = b"{}"
    resp.json.return_value = json_payload
    return resp


def test_encode_json_stringifies_dicts_and_lists_and_drops_none():
    encoded = _encode({"a": {"x": 1}, "b": [1, 2], "c": None, "d": "plain"})
    assert encoded["a"] == '{"x": 1}'
    assert encoded["b"] == "[1, 2]"
    assert "c" not in encoded
    assert encoded["d"] == "plain"


@patch("meta_ads_mcp.graph_api.requests.request")
def test_create_campaign_posts_expected_params(mock_request):
    mock_request.return_value = _mock_response({"id": "campaign123"})
    client = GraphAPIClient(access_token="tok", api_version="v21.0")

    result = client.create_campaign(account_id="act_1", name="My Campaign", objective="OUTCOME_TRAFFIC")

    assert result == {"id": "campaign123"}
    args, kwargs = mock_request.call_args
    assert args[0] == "POST"
    assert args[1] == "https://graph.facebook.com/v21.0/act_1/campaigns"
    data = kwargs["data"]
    assert data["name"] == "My Campaign"
    assert data["objective"] == "OUTCOME_TRAFFIC"
    assert data["status"] == "PAUSED"
    assert data["access_token"] == "tok"
    assert data["special_ad_categories"] == "[]"


@patch("meta_ads_mcp.graph_api.requests.request")
def test_create_adset_json_encodes_targeting_and_promoted_object(mock_request):
    mock_request.return_value = _mock_response({"id": "adset123"})
    client = GraphAPIClient(access_token="tok")

    client.create_adset(
        account_id="act_1",
        campaign_id="c1",
        name="Batch 1",
        targeting={"geo_locations": {"countries": ["DE"]}},
        optimization_goal="LINK_CLICKS",
        promoted_object={"pixel_id": "px1", "custom_event_type": "PURCHASE"},
    )

    data = mock_request.call_args.kwargs["data"]
    assert data["targeting"] == '{"geo_locations": {"countries": ["DE"]}}'
    assert data["promoted_object"] == '{"pixel_id": "px1", "custom_event_type": "PURCHASE"}'
    assert data["billing_event"] == "IMPRESSIONS"


@patch("meta_ads_mcp.graph_api.requests.request")
def test_create_ad_creative_builds_object_story_spec(mock_request):
    mock_request.return_value = _mock_response({"id": "creative123"})
    client = GraphAPIClient(access_token="tok")

    client.create_ad_creative(
        account_id="act_1",
        name="Creative A",
        page_id="page1",
        link_url="https://example.com",
        message="body copy",
        image_hash="hash1",
        headline="Save 20%",
    )

    import json as _json

    data = mock_request.call_args.kwargs["data"]
    spec = _json.loads(data["object_story_spec"])
    assert spec["page_id"] == "page1"
    assert spec["link_data"]["link"] == "https://example.com"
    assert spec["link_data"]["image_hash"] == "hash1"
    assert spec["link_data"]["name"] == "Save 20%"


@patch("meta_ads_mcp.graph_api.requests.request")
def test_error_response_raises_graph_api_error(mock_request):
    mock_request.return_value = _mock_response({"error": {"message": "Invalid token"}}, status_code=400)
    client = GraphAPIClient(access_token="bad-token")

    try:
        client.create_campaign(account_id="act_1", name="x", objective="OUTCOME_TRAFFIC")
    except GraphAPIError as exc:
        assert "Invalid token" in str(exc)
        assert exc.status_code == 400
    else:
        raise AssertionError("expected GraphAPIError")


@patch("meta_ads_mcp.graph_api.requests.request")
def test_get_insights_uses_get_with_query_params(mock_request):
    mock_request.return_value = _mock_response({"data": [{"impressions": "100"}]})
    client = GraphAPIClient(access_token="tok")

    client.get_insights(object_id="ad1", time_range={"since": "2026-01-01", "until": "2026-01-07"})

    args, kwargs = mock_request.call_args
    assert args[0] == "GET"
    assert kwargs["data"] is None
    assert kwargs["params"]["level"] == "ad"
    assert kwargs["params"]["time_range"] == '{"since": "2026-01-01", "until": "2026-01-07"}'
