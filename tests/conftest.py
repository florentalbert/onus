"""Une fausse API et un client MCP branché en mémoire sur le serveur."""
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from mcp import Client

import server
from api_client import ApiClient

NOW = datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


TEMPLATES = [
    {"id": "BENCH", "title": "Bench Press (Barbell)", "type": "weight_reps",
     "primary_muscle_group": "chest", "secondary_muscle_groups": ["triceps", "shoulders"]},
    {"id": "SQUAT", "title": "Squat (Barbell)", "type": "weight_reps",
     "primary_muscle_group": "quadriceps", "secondary_muscle_groups": ["glutes"]},
]


def _workout(i: int) -> dict:
    """Séance n° i : il y a 3 × i jours (moins une heure), plus lourde quand elle est récente."""
    start = NOW - timedelta(days=3 * i, hours=1)
    return {
        "id": f"w{i}",
        "title": f"Séance {i}",
        "start_time": _iso(start),
        "end_time": _iso(start + timedelta(hours=1)),
        "exercises": [
            {"exercise_template_id": "BENCH", "title": "Bench Press (Barbell)", "sets": [
                {"type": "warmup", "weight_kg": 40, "reps": 10},
                *[{"type": "normal", "weight_kg": 70 - i, "reps": 8} for _ in range(3)],
            ]},
            {"exercise_template_id": "SQUAT", "title": "Squat (Barre)", "sets": [  # titre localisé, comme dans Hevy
                {"type": "normal", "weight_kg": 100, "reps": 5} for _ in range(2)
            ]},
        ],
    }


WORKOUTS = [_workout(i) for i in range(12)]  # de la plus récente à la plus ancienne


def fake_api(request: httpx.Request) -> httpx.Response:
    """Imite les endpoints utilisés par api_client.py."""
    path = request.url.path
    if path == "/v1/workouts":
        page = int(request.url.params["page"])
        size = int(request.url.params["pageSize"])
        chunk = WORKOUTS[(page - 1) * size: page * size]
        page_count = -(-len(WORKOUTS) // size)  # division arrondie au-dessus
        return httpx.Response(200, json={"page": page, "page_count": page_count, "workouts": chunk})
    if path.startswith("/v1/workouts/"):
        found = [w for w in WORKOUTS if w["id"] == path.rsplit("/", 1)[1]]
        return httpx.Response(200, json=found[0]) if found else httpx.Response(404)
    if path == "/v1/exercise_templates":
        return httpx.Response(200, json={"page": 1, "page_count": 1, "exercise_templates": TEMPLATES})
    return httpx.Response(404)


@pytest.fixture
def anyio_backend() -> str:
    """Les tests async tournent avec le plugin pytest d'anyio, sur asyncio."""
    return "asyncio"


@pytest.fixture
def api_calls(monkeypatch) -> list[httpx.Request]:
    """Branche le serveur sur la fausse API et renvoie la liste des requêtes reçues."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return fake_api(request)

    client = ApiClient("cle-de-test", "https://api.test", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(server, "_client", client)
    monkeypatch.setattr(server, "_templates", None, raising=False)  # cache de l'étape 4
    return calls


@pytest.fixture(params=["legacy", "2026-07-28"])
def mode(request) -> str:
    """Chaque test qui utilise ce paramètre tourne deux fois : client legacy et client 2026-07-28."""
    return request.param


@pytest.fixture
async def mcp_client(api_calls, mode):
    async with Client(server.mcp, mode=mode) as client:
        yield client
