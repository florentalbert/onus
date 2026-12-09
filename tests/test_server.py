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


# --- Étape 4 -----------------------------------------------------------------

async def test_ctx_is_not_in_schema(mcp_client):
    tools = {t.name: t for t in (await mcp_client.list_tools()).tools}
    assert "ctx" not in tools["weekly_volume"].input_schema["properties"]


async def test_weekly_volume(mcp_client):
    result = await mcp_client.call_tool("weekly_volume", {"weeks": 1})
    data = result.structured_content
    assert data["seances"] == 3  # il y a 0, 3 et 6 jours
    assert data["series_ponderees_par_semaine"] == {
        "chest": 9.0, "quadriceps": 6.0, "triceps": 4.5, "shoulders": 4.5, "glutes": 3.0,
    }


async def test_weekly_volume_reports_progress(mcp_client):
    updates = []

    async def on_progress(progress, total, message):
        updates.append((progress, total))

    await mcp_client.call_tool("weekly_volume", {"weeks": 4}, progress_callback=on_progress)
    assert updates == [(1, 2), (2, 2)]  # 12 séances, 10 par page


async def test_exercise_progress(mcp_client):
    result = await mcp_client.call_tool("exercise_progress", {"exercise": "bench", "weeks": 2})
    points = result.structured_content["points"]
    assert len(points) == 5
    assert [p["meilleure_serie"] for p in points][-1] == "70 kg x 8"  # chronologique


async def test_unknown_exercise_tells_the_model_what_to_do(mcp_client):
    result = await mcp_client.call_tool("exercise_progress", {"exercise": "curl"})
    assert result.is_error
    assert "onus://exercise-templates" in result.content[0].text


async def test_exercise_progress_matches_localized_title(mcp_client):
    """Le catalogue est en anglais, les séances dans la langue de l'utilisateur."""
    result = await mcp_client.call_tool("exercise_progress", {"exercise": "barre", "weeks": 2})
    data = result.structured_content
    assert data["exercices_retenus"] == ["Squat (Barre)"]  # nom des séances, pas « Squat (Barbell) »
    assert len(data["points"]) == 5

# --- Étapes 5 et 6 -------------------------------------------------------------

async def test_resources(mcp_client):
    catalog = await mcp_client.read_resource("onus://exercise-templates")
    assert catalog.contents[0].mime_type == "application/json"
    assert len(json.loads(catalog.contents[0].text)["exercices"]) == 2
    workout = await mcp_client.read_resource("onus://workout/w1")
    assert json.loads(workout.contents[0].text)["id"] == "w1"


async def test_unknown_workout_message_reaches_the_client(mcp_client):
    with pytest.raises(MCPError, match="introuvable"):
        await mcp_client.read_resource("onus://workout/inconnu")

async def test_weekly_review_prompt(mcp_client):
    prompt = await mcp_client.get_prompt("weekly_review", {"semaines": "2"})
    assert "weeks=2" in prompt.messages[0].content.text


# --- Étape 7.5 -----------------------------------------------------------------

def answering(action: str, content: dict | None = None):
    """Fabrique un callback d'elicitation qui répond toujours la même chose."""
    questions: list[str] = []

    async def callback(context, params):
        questions.append(params.message)
        return ElicitResult(action=action, content=content)

    return callback, questions


async def test_volume_vs_targets_asks_then_compares(api_calls, mode):
    callback, questions = answering("accept", {"minimum": 5, "maximum": 8})
    async with Client(server.mcp, mode=mode, elicitation_callback=callback) as client:
        result = await client.call_tool("volume_vs_targets", {"weeks": 1})
    assert len(questions) == 1
    muscles = result.structured_content["muscles"]
    assert muscles["chest"]["statut"] == "au-dessus"          # 9 séries
    assert muscles["quadriceps"]["statut"] == "dans la cible"  # 6 séries
    assert muscles["triceps"]["statut"] == "sous la cible"     # 4,5 séries


async def test_volume_vs_targets_when_user_declines(api_calls, mode):
    callback, _ = answering("decline")
    async with Client(server.mcp, mode=mode, elicitation_callback=callback) as client:
        result = await client.call_tool("volume_vs_targets", {})
    assert result.is_error
    assert "weekly_volume" in result.content[0].text


async def test_targets_are_not_in_schema(mcp_client):
    tools = {t.name: t for t in (await mcp_client.list_tools()).tools}
    assert "targets" not in tools["volume_vs_targets"].input_schema["properties"]
