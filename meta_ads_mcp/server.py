"""MCP server exposing Meta Ads campaign management as tools.

Run with `python -m meta_ads_mcp` (stdio transport). Configuration is read
from the environment: META_ACCESS_TOKEN (required), META_GRAPH_API_VERSION
(optional, defaults to a recent stable version).
"""

from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP

from .graph_api import DEFAULT_API_VERSION, GraphAPIClient

mcp = FastMCP("meta-ads-mcp")


def _client() -> GraphAPIClient:
    token = os.environ.get("META_ACCESS_TOKEN")
    if not token:
        raise RuntimeError("META_ACCESS_TOKEN environment variable is not set.")
    version = os.environ.get("META_GRAPH_API_VERSION", DEFAULT_API_VERSION)
    return GraphAPIClient(access_token=token, api_version=version)


# -- campaigns ---------------------------------------------------------------


@mcp.tool()
def create_campaign(
    account_id: str,
    name: str,
    objective: str,
    status: str = "PAUSED",
    bid_strategy: str | None = None,
    daily_budget: str | None = None,
    lifetime_budget: str | None = None,
) -> dict:
    """Create a Meta Ads campaign. objective e.g. OUTCOME_TRAFFIC, OUTCOME_SALES."""
    return _client().create_campaign(
        account_id=account_id,
        name=name,
        objective=objective,
        status=status,
        bid_strategy=bid_strategy,
        daily_budget=daily_budget,
        lifetime_budget=lifetime_budget,
    )


@mcp.tool()
def get_campaigns(account_id: str, limit: int = 25, status_filter: str | None = None) -> dict:
    """List campaigns on an ad account."""
    return _client().get_campaigns(account_id=account_id, limit=limit, status_filter=status_filter)


# -- ad sets -------------------------------------------------------------------


@mcp.tool()
def create_adset(
    account_id: str,
    campaign_id: str,
    name: str,
    targeting: dict,
    optimization_goal: str,
    daily_budget: str | None = None,
    lifetime_budget: str | None = None,
    bid_strategy: str | None = None,
    status: str = "PAUSED",
    promoted_object: dict | None = None,
) -> dict:
    """Create an ad set within a campaign. `targeting` is a Meta targeting spec
    (geo_locations, age_min/max, interests, custom_audiences, ...)."""
    return _client().create_adset(
        account_id=account_id,
        campaign_id=campaign_id,
        name=name,
        targeting=targeting,
        optimization_goal=optimization_goal,
        daily_budget=daily_budget,
        lifetime_budget=lifetime_budget,
        bid_strategy=bid_strategy,
        status=status,
        promoted_object=promoted_object,
    )


@mcp.tool()
def get_adsets(account_id: str, campaign_id: str | None = None, limit: int = 25) -> dict:
    """List ad sets, optionally scoped to a campaign."""
    return _client().get_adsets(account_id=account_id, campaign_id=campaign_id, limit=limit)


@mcp.tool()
def update_adset(adset_id: str, status: str | None = None, daily_budget: str | None = None) -> dict:
    """Update an ad set's status (e.g. ACTIVE/PAUSED) and/or daily budget."""
    return _client().update_adset(adset_id=adset_id, status=status, daily_budget=daily_budget)


# -- creatives ---------------------------------------------------------------


@mcp.tool()
def upload_ad_image(account_id: str, image_path: str, name: str) -> dict:
    """Upload a local image file and return its Meta image hash."""
    return _client().upload_ad_image(account_id=account_id, image_path=image_path, name=name)


@mcp.tool()
def create_ad_creative(
    account_id: str,
    name: str,
    page_id: str,
    link_url: str,
    message: str,
    image_hash: str | None = None,
    headline: str | None = None,
    description: str | None = None,
) -> dict:
    """Create an ad creative (single image link ad) from an uploaded image_hash."""
    return _client().create_ad_creative(
        account_id=account_id,
        name=name,
        page_id=page_id,
        link_url=link_url,
        message=message,
        image_hash=image_hash,
        headline=headline,
        description=description,
    )


@mcp.tool()
def update_ad_creative(
    creative_id: str,
    name: str | None = None,
    message: str | None = None,
    headline: str | None = None,
) -> dict:
    """Update an existing ad creative's copy."""
    return _client().update_ad_creative(creative_id=creative_id, name=name, message=message, headline=headline)


# -- ads -------------------------------------------------------------------------


@mcp.tool()
def create_ad(account_id: str, name: str, adset_id: str, creative_id: str, status: str = "PAUSED") -> dict:
    """Create an ad in an ad set from an existing creative."""
    return _client().create_ad(
        account_id=account_id, name=name, adset_id=adset_id, creative_id=creative_id, status=status
    )


@mcp.tool()
def get_ads(
    account_id: str,
    campaign_id: str | None = None,
    adset_id: str | None = None,
    limit: int = 25,
) -> dict:
    """List ads, optionally scoped to a campaign or ad set."""
    return _client().get_ads(account_id=account_id, campaign_id=campaign_id, adset_id=adset_id, limit=limit)


@mcp.tool()
def update_ad(ad_id: str, status: str | None = None, bid_amount: str | None = None) -> dict:
    """Update an ad's status (e.g. to pause it) and/or bid amount."""
    return _client().update_ad(ad_id=ad_id, status=status, bid_amount=bid_amount)


# -- insights ------------------------------------------------------------------


@mcp.tool()
def get_insights(
    object_id: str,
    level: str = "ad",
    time_range: dict | None = None,
    breakdown: str | None = None,
) -> dict:
    """Fetch performance insights (impressions, clicks, ctr, spend) for a
    campaign/adset/ad id. time_range e.g. {"since": "2026-07-01", "until": "2026-07-16"}."""
    return _client().get_insights(object_id=object_id, level=level, time_range=time_range, breakdown=breakdown)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
