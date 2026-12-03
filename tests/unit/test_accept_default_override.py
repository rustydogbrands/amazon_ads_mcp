"""Accept negotiation when the request carries only the httpx default.

httpx adds ``Accept: */*`` to every request, and FastMCP's OpenAPI tools copy
the client's default headers into the request they build. The media registry
must treat that library default as "not chosen", or vendor-typed Amazon Ads
endpoints receive ``application/json`` (from the download-accept fallback) and
answer 415 or 404.

These tests build requests the way generated tools do (client default headers
copied in) and load the media registry from the real dist specs.
"""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
import pytest_asyncio

from amazon_ads_mcp.utils.header_resolver import HeaderNameResolver
from amazon_ads_mcp.utils.http_client import AuthenticatedClient
from amazon_ads_mcp.utils.media import MediaTypeRegistry

RESOURCES = (
    Path(__file__).resolve().parents[2] / "dist" / "openapi" / "resources"
)
SPECS = (
    "SponsoredProducts.json",
    "SponsoredBrandsV4.json",
    "AccountsProfiles.json",
    "AccountsAdsAccounts.json",
)
BASE = "https://advertising-api.amazon.com"


def _load_registry() -> MediaTypeRegistry:
    registry = MediaTypeRegistry()
    for name in SPECS:
        with open(RESOURCES / name, encoding="utf-8") as fh:
            registry.add_from_spec(json.load(fh))
    return registry


@pytest.fixture
def mock_auth_manager():
    manager = AsyncMock()
    manager.get_headers = AsyncMock(
        return_value={
            "Authorization": "Bearer test-token",
            "Amazon-Advertising-API-ClientId": "test-client-id",
            "Amazon-Advertising-API-Scope": "test-profile-id",
        }
    )
    manager.provider = MagicMock()
    manager.provider.requires_identity_region_routing = MagicMock(
        return_value=False
    )
    manager.provider.headers_are_identity_specific = MagicMock(
        return_value=False
    )
    manager.provider.region_controlled_by_identity = MagicMock(
        return_value=False
    )
    manager.provider.provider_type = "direct"
    manager.get_active_identity = MagicMock(return_value=None)
    return manager


@pytest_asyncio.fixture
async def client(mock_auth_manager):
    c = AuthenticatedClient(
        auth_manager=mock_auth_manager,
        media_registry=_load_registry(),
        header_resolver=HeaderNameResolver(),
    )
    yield c
    await c.aclose()


def _tool_request(client, method, path, body=None, headers=None):
    """Build a request the way FastMCP's OpenAPI tools do."""
    merged = httpx.Headers(
        client.headers
    )  # carries httpx's default Accept: */*
    for key, value in (headers or {}).items():
        merged[key] = value  # case-insensitive replace, as a tool header would
    return httpx.Request(method, BASE + path, headers=merged, json=body)


async def _accept_after_inject(client, method, path, body=None, headers=None):
    request = _tool_request(client, method, path, body, headers)
    assert request.headers.get("Accept") == (headers or {}).get(
        "Accept", "*/*"
    )
    await client._inject_headers(request)
    return request


@pytest.mark.asyncio
async def test_sb_v4_campaign_list_gets_vendor_accept(client):
    r = await _accept_after_inject(client, "POST", "/sb/v4/campaigns/list", {})
    assert r.headers["Accept"] == "application/vnd.sbcampaignresource.v4+json"
    assert (
        r.headers["Content-Type"]
        == "application/vnd.sbcampaignresource.v4+json"
    )


@pytest.mark.asyncio
async def test_sb_v4_campaign_update_gets_vendor_accept(client):
    r = await _accept_after_inject(
        client, "PUT", "/sb/v4/campaigns", {"campaigns": [{"campaignId": "1"}]}
    )
    assert r.headers["Accept"] == "application/vnd.sbcampaignresource.v4+json"
    assert (
        r.headers["Content-Type"]
        == "application/vnd.sbcampaignresource.v4+json"
    )


@pytest.mark.asyncio
async def test_sp_campaign_list_prefers_vendor_type(client):
    r = await _accept_after_inject(client, "POST", "/sp/campaigns/list", {})
    assert r.headers["Accept"] == "application/vnd.spCampaign.v3+json"


@pytest.mark.asyncio
async def test_ads_accounts_list_gets_vendor_accept(client):
    r = await _accept_after_inject(client, "POST", "/adsAccounts/list", {})
    assert (
        r.headers["Accept"] == "application/vnd.listaccountsresource.v1+json"
    )


@pytest.mark.asyncio
async def test_multi_version_operation_picks_v1_for_both_headers(client):
    r = await _accept_after_inject(
        client, "POST", "/sp/rules/optimization", {}
    )
    assert r.headers["Accept"] == "application/vnd.spoptimizationrules.v1+json"
    assert (
        r.headers["Content-Type"]
        == "application/vnd.spoptimizationrules.v1+json"
    )


@pytest.mark.asyncio
async def test_budget_rules_stay_json(client):
    r = await _accept_after_inject(client, "POST", "/sp/budgetRules", {})
    assert r.headers["Accept"] == "application/json"


@pytest.mark.asyncio
async def test_profiles_stay_json(client):
    r = await _accept_after_inject(client, "GET", "/v2/profiles")
    assert r.headers["Accept"] == "application/json"


@pytest.mark.asyncio
async def test_explicit_accept_is_kept(client):
    r = await _accept_after_inject(
        client,
        "POST",
        "/sp/campaigns/list",
        {},
        headers={"Accept": "application/json"},
    )
    assert r.headers["Accept"] == "application/json"


@pytest.mark.asyncio
async def test_export_download_keeps_export_types(client):
    r = await _accept_after_inject(client, "GET", "/exports/abc123")
    assert r.headers["Accept"].startswith("application/vnd.")
    assert "export" in r.headers["Accept"]


@pytest.mark.asyncio
async def test_unknown_address_falls_back_to_json(client):
    r = await _accept_after_inject(client, "GET", "/not/in/any/spec")
    assert r.headers["Accept"] == "application/json"


@pytest.mark.asyncio
async def test_send_path_sets_vendor_accept(client):
    request = _tool_request(client, "POST", "/sb/v4/campaigns/list", {})
    with patch.object(
        httpx.AsyncClient, "send", new_callable=AsyncMock
    ) as mock_send:
        mock_send.return_value = httpx.Response(200, json={"campaigns": []})
        await client.send(request)
        sent = mock_send.call_args[0][0]
    assert (
        sent.headers["Accept"] == "application/vnd.sbcampaignresource.v4+json"
    )
