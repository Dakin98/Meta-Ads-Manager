"""Thin, dependency-light client for the Meta Marketing (Graph) API.

No SDK, no third-party ads platform in between -- just HTTP calls against
graph.facebook.com using a user- or system-user access token you control.
"""

from __future__ import annotations

import json
from typing import Any

import requests

DEFAULT_API_VERSION = "v21.0"


class GraphAPIError(RuntimeError):
    """Raised when the Graph API responds with an error payload."""

    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self.payload = payload
        error = payload.get("error", {})
        message = error.get("message", str(payload))
        super().__init__(f"Graph API error ({status_code}): {message}")


def _encode(params: dict[str, Any]) -> dict[str, Any]:
    """Graph API takes form-encoded requests; dict/list values must be
    JSON-stringified. None values are dropped."""
    encoded = {}
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, (dict, list)):
            encoded[key] = json.dumps(value)
        else:
            encoded[key] = value
    return encoded


class GraphAPIClient:
    def __init__(self, access_token: str, api_version: str = DEFAULT_API_VERSION, timeout: int = 30):
        self._token = access_token
        self._base_url = f"https://graph.facebook.com/{api_version}"
        self._timeout = timeout

    # -- low level -----------------------------------------------------

    def _request(self, method: str, path: str, **params) -> dict:
        url = f"{self._base_url}/{path.lstrip('/')}"
        data = _encode(params)
        data["access_token"] = self._token
        response = requests.request(
            method,
            url,
            params=data if method == "GET" else None,
            data=data if method != "GET" else None,
            timeout=self._timeout,
        )
        payload = response.json() if response.content else {}
        if response.status_code >= 400 or "error" in payload:
            raise GraphAPIError(response.status_code, payload)
        return payload

    def get(self, path: str, **params) -> dict:
        return self._request("GET", path, **params)

    def post(self, path: str, **params) -> dict:
        return self._request("POST", path, **params)

    # -- campaigns -----------------------------------------------------

    def create_campaign(
        self,
        *,
        account_id: str,
        name: str,
        objective: str,
        status: str = "PAUSED",
        special_ad_categories: list[str] | None = None,
        bid_strategy: str | None = None,
        daily_budget: str | None = None,
        lifetime_budget: str | None = None,
    ) -> dict:
        return self.post(
            f"{account_id}/campaigns",
            name=name,
            objective=objective,
            status=status,
            special_ad_categories=special_ad_categories if special_ad_categories is not None else [],
            bid_strategy=bid_strategy,
            daily_budget=daily_budget,
            lifetime_budget=lifetime_budget,
        )

    def get_campaigns(self, *, account_id: str, limit: int = 25, status_filter: str | None = None) -> dict:
        return self.get(
            f"{account_id}/campaigns",
            fields="id,name,objective,status,created_time",
            limit=limit,
            effective_status=[status_filter] if status_filter else None,
        )

    # -- ad sets ---------------------------------------------------------

    def create_adset(
        self,
        *,
        account_id: str,
        campaign_id: str,
        name: str,
        targeting: dict,
        optimization_goal: str,
        billing_event: str = "IMPRESSIONS",
        daily_budget: str | None = None,
        lifetime_budget: str | None = None,
        bid_strategy: str | None = None,
        status: str = "PAUSED",
        promoted_object: dict | None = None,
    ) -> dict:
        return self.post(
            f"{account_id}/adsets",
            name=name,
            campaign_id=campaign_id,
            targeting=targeting,
            optimization_goal=optimization_goal,
            billing_event=billing_event,
            daily_budget=daily_budget,
            lifetime_budget=lifetime_budget,
            bid_strategy=bid_strategy,
            status=status,
            promoted_object=promoted_object,
        )

    def get_adsets(self, *, account_id: str, campaign_id: str | None = None, limit: int = 25) -> dict:
        scope = campaign_id if campaign_id else account_id
        return self.get(
            f"{scope}/adsets",
            fields="id,name,status,daily_budget,optimization_goal",
            limit=limit,
        )

    def update_adset(self, *, adset_id: str, status: str | None = None, daily_budget: str | None = None) -> dict:
        return self.post(adset_id, status=status, daily_budget=daily_budget)

    # -- creatives -------------------------------------------------------

    def upload_ad_image(self, *, account_id: str, image_path: str, name: str) -> dict:
        url = f"{self._base_url}/{account_id}/adimages"
        with open(image_path, "rb") as f:
            files = {name: (name, f)}
            data = {"access_token": self._token}
            response = requests.post(url, files=files, data=data, timeout=self._timeout)
        payload = response.json() if response.content else {}
        if response.status_code >= 400 or "error" in payload:
            raise GraphAPIError(response.status_code, payload)
        return payload

    def create_ad_creative(
        self,
        *,
        account_id: str,
        name: str,
        page_id: str,
        link_url: str,
        message: str,
        image_hash: str | None = None,
        headline: str | None = None,
        description: str | None = None,
    ) -> dict:
        link_data: dict[str, Any] = {"link": link_url, "message": message}
        if image_hash:
            link_data["image_hash"] = image_hash
        if headline:
            link_data["name"] = headline
        if description:
            link_data["description"] = description

        object_story_spec = {"page_id": page_id, "link_data": link_data}
        return self.post(
            f"{account_id}/adcreatives",
            name=name,
            object_story_spec=object_story_spec,
        )

    def update_ad_creative(
        self,
        *,
        creative_id: str,
        name: str | None = None,
        message: str | None = None,
        headline: str | None = None,
    ) -> dict:
        return self.post(creative_id, name=name, message=message, headline=headline)

    # -- ads ---------------------------------------------------------------

    def create_ad(
        self,
        *,
        account_id: str,
        name: str,
        adset_id: str,
        creative_id: str,
        status: str = "PAUSED",
    ) -> dict:
        return self.post(
            f"{account_id}/ads",
            name=name,
            adset_id=adset_id,
            creative={"creative_id": creative_id},
            status=status,
        )

    def get_ads(
        self,
        *,
        account_id: str,
        campaign_id: str | None = None,
        adset_id: str | None = None,
        limit: int = 25,
    ) -> dict:
        scope = adset_id or campaign_id or account_id
        return self.get(f"{scope}/ads", fields="id,name,status,creative", limit=limit)

    def update_ad(self, *, ad_id: str, status: str | None = None, bid_amount: str | None = None) -> dict:
        return self.post(ad_id, status=status, bid_amount=bid_amount)

    # -- insights ------------------------------------------------------------

    def get_insights(
        self,
        *,
        object_id: str,
        level: str = "ad",
        time_range: dict | None = None,
        breakdown: str | None = None,
        fields: str = "impressions,clicks,ctr,spend",
    ) -> dict:
        return self.get(
            f"{object_id}/insights",
            level=level,
            fields=fields,
            time_range=time_range,
            breakdowns=breakdown,
        )
