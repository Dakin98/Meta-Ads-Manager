"""Thin wrapper around the meta-ads-mcp server (https://github.com/pipeboard-co/meta-ads-mcp).

The server is a hosted MCP endpoint reachable over streamable HTTP. This
module hides the async MCP session handling behind a small synchronous
facade so the rest of the codebase (state store, phase logic, CLI) doesn't
need to know anything about MCP transports or tool-call plumbing.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from .config import Settings


class MetaAdsMCPError(RuntimeError):
    """Raised when the MCP server returns an error result for a tool call."""


class MetaAdsMCPClient:
    """Synchronous facade over the meta-ads-mcp tool set.

    Each public method maps 1:1 to an MCP tool exposed by the server. Tool
    names/parameters follow the meta-ads-mcp README; if the server's schema
    drifts, this is the only place that needs updating.
    """

    def __init__(self, settings: Settings):
        self._settings = settings

    # -- low level -----------------------------------------------------

    async def _call_async(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        arguments = {k: v for k, v in arguments.items() if v is not None}
        async with streamablehttp_client(self._settings.authenticated_mcp_url) as (
            read,
            write,
            _get_session_id,
        ):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments)
                if result.isError:
                    raise MetaAdsMCPError(
                        f"{tool_name} failed: {_text_of(result)}"
                    )
                return _parse_result(result)

    def call(self, tool_name: str, **arguments: Any) -> Any:
        return asyncio.run(self._call_async(tool_name, arguments))

    # -- campaigns -------------------------------------------------------

    def create_campaign(
        self,
        *,
        name: str,
        objective: str,
        status: str = "PAUSED",
        bid_strategy: str | None = None,
        daily_budget: str | None = None,
        lifetime_budget: str | None = None,
    ) -> dict:
        return self.call(
            "mcp_meta_ads_create_campaign",
            account_id=self._settings.ad_account_id,
            name=name,
            objective=objective,
            status=status,
            bid_strategy=bid_strategy,
            daily_budget=daily_budget,
            lifetime_budget=lifetime_budget,
        )

    # -- ad sets -----------------------------------------------------------

    def create_adset(
        self,
        *,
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
        return self.call(
            "mcp_meta_ads_create_adset",
            account_id=self._settings.ad_account_id,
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

    # -- creatives -----------------------------------------------------

    def upload_ad_image(self, *, image_path: str, name: str) -> dict:
        return self.call(
            "mcp_meta_ads_upload_ad_image",
            account_id=self._settings.ad_account_id,
            image_path=image_path,
            name=name,
        )

    def create_ad_creative(
        self,
        *,
        name: str,
        image_hash: str | None = None,
        link_url: str,
        message: str,
        headline: str | None = None,
        description: str | None = None,
    ) -> dict:
        return self.call(
            "mcp_meta_ads_create_ad_creative",
            account_id=self._settings.ad_account_id,
            name=name,
            image_hash=image_hash,
            page_id=self._settings.page_id,
            link_url=link_url,
            message=message,
            headline=headline,
            description=description,
        )

    # -- ads -------------------------------------------------------------

    def create_ad(
        self,
        *,
        name: str,
        adset_id: str,
        creative_id: str,
        status: str = "PAUSED",
    ) -> dict:
        return self.call(
            "mcp_meta_ads_create_ad",
            account_id=self._settings.ad_account_id,
            name=name,
            adset_id=adset_id,
            creative_id=creative_id,
            status=status,
        )

    def update_ad(self, *, ad_id: str, status: str | None = None, bid_amount: str | None = None) -> dict:
        return self.call(
            "mcp_meta_ads_update_ad",
            ad_id=ad_id,
            status=status,
            bid_amount=bid_amount,
        )

    def update_adset(self, *, adset_id: str, status: str | None = None, daily_budget: str | None = None) -> dict:
        return self.call(
            "mcp_meta_ads_update_adset",
            adset_id=adset_id,
            status=status,
            daily_budget=daily_budget,
        )

    # -- insights ----------------------------------------------------------

    def get_insights(
        self,
        *,
        object_id: str,
        level: str = "ad",
        time_range: dict | None = None,
        breakdown: str | None = None,
    ) -> list[dict]:
        result = self.call(
            "mcp_meta_ads_get_insights",
            object_id=object_id,
            level=level,
            time_range=time_range,
            breakdown=breakdown,
        )
        if isinstance(result, dict) and "data" in result:
            return result["data"]
        if isinstance(result, list):
            return result
        return []


def _text_of(result: Any) -> str:
    parts = []
    for block in getattr(result, "content", []) or []:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return " ".join(parts) or str(result)


def _parse_result(result: Any) -> Any:
    """MCP tool results come back as content blocks; meta-ads-mcp returns JSON text."""
    text = _text_of(result)
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text
