"""Thin wrapper around our own meta_ads_mcp server (see ../meta_ads_mcp/).

The server is spawned locally as a subprocess and talked to over stdio --
no external hosted service, no third-party token. This module hides the
async MCP session handling behind a small synchronous facade so the rest
of the codebase (state store, phase logic, CLI) doesn't need to know
anything about MCP transports or tool-call plumbing.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .config import Settings


class MetaAdsMCPError(RuntimeError):
    """Raised when the MCP server returns an error result for a tool call."""


class MetaAdsMCPClient:
    """Synchronous facade over the meta_ads_mcp tool set.

    Each public method maps 1:1 to a tool exposed by meta_ads_mcp/server.py.
    Since we own both sides, tool names/parameters are kept in lockstep --
    if you rename a tool in the server, update the matching call() here.
    """

    def __init__(self, settings: Settings):
        self._settings = settings

    # -- low level -----------------------------------------------------

    def _server_params(self) -> StdioServerParameters:
        return StdioServerParameters(
            command=self._settings.mcp_command,
            args=self._settings.mcp_args,
            env={
                "META_ACCESS_TOKEN": self._settings.access_token,
                "META_GRAPH_API_VERSION": self._settings.graph_api_version,
            },
        )

    async def _call_async(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        arguments = {k: v for k, v in arguments.items() if v is not None}
        async with stdio_client(self._server_params()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments)
                if result.isError:
                    raise MetaAdsMCPError(f"{tool_name} failed: {_text_of(result)}")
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
            "create_campaign",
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
            "create_adset",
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
            "upload_ad_image",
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
            "create_ad_creative",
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
            "create_ad",
            account_id=self._settings.ad_account_id,
            name=name,
            adset_id=adset_id,
            creative_id=creative_id,
            status=status,
        )

    def update_ad(self, *, ad_id: str, status: str | None = None, bid_amount: str | None = None) -> dict:
        return self.call(
            "update_ad",
            ad_id=ad_id,
            status=status,
            bid_amount=bid_amount,
        )

    def update_adset(self, *, adset_id: str, status: str | None = None, daily_budget: str | None = None) -> dict:
        return self.call(
            "update_adset",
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
            "get_insights",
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
    """MCP tool results come back as content blocks; our server returns JSON text."""
    text = _text_of(result)
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text
