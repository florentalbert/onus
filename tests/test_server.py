"""Tests de bout en bout : un vrai client MCP parle au serveur, qui parle à la fausse API."""
import json

import pytest
from mcp import Client
from mcp.shared.exceptions import MCPError
from mcp.types import ElicitResult

import server

pytestmark = pytest.mark.anyio


# --- Étape 3 -----------------------------------------------------------------

async def test_protocol_version(mcp_client, mode):
    expected = "2025-11-25" if mode == "legacy" else "2026-07-28"
    assert mcp_client.protocol_version == expected


async def test_tool_schema(mcp_client):
    tools = {t.name: t for t in (await mcp_client.list_tools()).tools}
    limit = tools["list_recent_workouts"].input_schema["properties"]["limit"]
    assert (limit["minimum"], limit["maximum"], limit["default"]) == (1, 10, 5)
    assert tools["list_recent_workouts"].annotations.read_only_hint is True


async def test_list_recent_workouts(mcp_client, api_calls):
    result = await mcp_client.call_tool("list_recent_workouts", {"limit": 3})
    assert not result.is_error
    workouts = result.structured_content["result"]
    assert [w["id"] for w in workouts] == ["w0", "w1", "w2"]
    assert workouts[0]["series_de_travail"] == 5  # 3 bench + 2 squat, échauffement exclu
    assert api_calls[0].headers["api-key"] == "cle-de-test"


async def test_limit_out_of_bounds_is_rejected(mcp_client, api_calls):
    result = await mcp_client.call_tool("list_recent_workouts", {"limit": 50})
    assert result.is_error
    assert api_calls == []  # rejeté avant tout appel réseau

