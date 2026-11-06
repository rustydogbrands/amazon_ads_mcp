"""Amazon Agent Policy: every outgoing request carries "Agent/<name>".

Rusty Dog Brands fork test (2026-11-06). Uses an httpx MockTransport so no
network call is made.
"""

import httpx
import pytest

from amazon_ads_mcp.utils.agent_identity import AGENT_HEADERS, AGENT_USER_AGENT
from amazon_ads_mcp.utils.http.client_manager import HTTPClientManager
from amazon_ads_mcp.utils.http_client import AuthenticatedClient


def test_tag_format():
    assert AGENT_USER_AGENT.startswith("Agent/")
    assert AGENT_HEADERS == {"User-Agent": AGENT_USER_AGENT}


def test_authenticated_client_default_header():
    client = AuthenticatedClient()
    assert client.headers["User-Agent"] == AGENT_USER_AGENT


@pytest.mark.asyncio
async def test_shared_client_factory_sends_tag():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["ua"] = request.headers.get("user-agent")
        return httpx.Response(200, json={})

    manager = HTTPClientManager()
    # A unique base_url forces a fresh client (the manager caches by config).
    client = await manager.get_client(
        base_url="https://agent-tag-test.invalid",
        transport=httpx.MockTransport(handler),
        headers={"User-Agent": "something-else", "X-Test": "1"},
    )
    try:
        await client.get("/v2/profiles")
    finally:
        await manager.close_all()
    assert seen["ua"] == AGENT_USER_AGENT
