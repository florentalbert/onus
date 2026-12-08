# Tuto — Construire Onus, un serveur MCP pour Hevy, en Python (1 journée)

Dec 8, 2026 · @Florent A.

## Objectif et périmètre

À la fin de la journée, tu as **Onus**, un serveur MCP Python qui interroge ton compte Hevy et qui tourne dans Claude Code. Il calcule ton volume hebdomadaire pondéré (série directe = 1, synergiste = 0,5). Il est en lecture seule : il ne modifie jamais ton compte.

**Nommage.** Le code ne mentionne jamais Hevy, pour éviter tout problème de droit sur le nom : le serveur, les modules, les classes, les variables d'environnement et les URI s'appellent `onus`. L'adresse de l'API Hevy vit uniquement dans le fichier `.env` (`ONUS_API_URL`). Ce tuto, lui, parle de Hevy quand il décrit l'API.

Ce tuto applique les deux cours d'Anthropic Academy dans l'ordre :

- **Introduction to Model Context Protocol** : tools, Inspector, resources directes et paramétrées, prompts, choix de la bonne primitive.
- **Model Context Protocol: Advanced Topics** : sampling, notifications de log et de progression, roots, messages JSON-RPC, transports stdio et Streamable HTTP, stateless HTTP.

Le serveur final expose :

| Primitive | Nom | Rôle |
| --- | --- | --- |
| Tool | `list_recent_workouts` | Liste compacte des dernières séances |
| Tool | `exercise_progress` | Évolution charge / reps / 1RM estimé d'un exercice |
| Tool | `weekly_volume` | Volume pondéré par groupe musculaire, agrégé côté serveur |
| Tool | `volume_vs_targets` | Compare le volume à tes cibles, demandées pendant l'appel (elicitation) |
| Resource | `onus://exercise-templates` | Catalogue d'exercices (mis en cache) |
| Resource template | `onus://workout/{workout_id}` | Détail d'une séance |
| Prompt | `weekly_review` | Bilan hebdo guidé |

### Comment travailler avec ce tuto

- **Le code d'infrastructure est fourni** : client HTTP, squelette du serveur, fixtures de test. Tu le recopies et tu le lis.
- **Le code qui applique les notions est à écrire toi-même** : les blocs marqués **Exercice** donnent la signature, la docstring, des indices et les tests. Les solutions sont dans les annexes, à ne lire qu'après avoir essayé.
- **Le fichier `server.py` complet est dans l'Annexe C.** Si les consignes « remplace cette ligne » ou « ajoute sous cette fonction » te perdent, compare ton fichier à celui-là.
- **Chaque étape finit par des questions de compréhension**, avec les réponses dans l'Annexe D. Réponds-y de tête avant de passer à la suite.
- **Les tests valident chaque étape.** Un vrai client MCP du SDK se connecte en mémoire à ton serveur, qui interroge une fausse API. Chaque test tourne deux fois : avec un client legacy (protocole 2025-11-25) et avec un client 2026-07-28. Tu vois ainsi concrètement ce que la nouvelle spec change.

### Prérequis

- [ ] Abonnement Hevy Pro actif
- [ ] Clé API générée dans l'app web Hevy : Settings → Developer (`hevy.com/settings?developer`)
- [ ] Python 3.12+ et [uv](https://docs.astral.sh/uv/) installés
- [ ] Node.js installé (pour lancer MCP Inspector via `npx`)
- [ ] Claude Code installé

Les extraits de code suivent le SDK Python **v2** (`uv add mcp` installe la 2.x ; ce tuto a été vérifié avec la 2.3.0). Les cours ont été tournés avec la v1 : le code des vidéos diffère, voir la section Rappels.

## Planning de la journée

La journée fait environ 7 h de travail effectif. Les étapes 1 à 6 forment le cœur du projet. L'étape 7 (sujets avancés) peut être réduite si tu prends du retard, mais garde l'exercice 7.5.

| Créneau | Étape | Livrable | Cours appliqué |
| --- | --- | --- | --- |
| 10:00 – 10:30 | 1. Setup | Projet uv, SDK installé, clé API chargée | Intro : Project setup |
| 10:30 – 11:30 | 2. Client API | `api_client.py` + fixtures JSON réelles | — |
| 11:30 – 12:45 | 3. Premier tool | `list_recent_workouts`, premiers tests MCP, Inspector | Intro : Defining tools, Server inspector |
| 12:45 – 13:45 | Pause |  |  |
| 13:45 – 15:30 | 4. Volume pondéré (exercice) | `analysis.py`, `weekly_volume`, `exercise_progress` | Intro : tools ; Advanced : progress |
| 15:30 – 16:15 | 5–6. Resources et prompts | 2 resources, 1 prompt | Intro : Resources, Prompts |
| 16:15 – 17:30 | 7. Sujets avancés | Logging, HTTP, exercice elicitation | Advanced : tous les modules |
| 17:30 – 18:00 | 8. Claude Code | Serveur branché et testé de bout en bout | Intro : Connecting with MCP clients |

## Rappels des deux cours et écarts avec le SDK actuel

Les deux cours ont été tournés avec le SDK Python v1 et le protocole de 2025. Le SDK v2 et la spec 2026-07-28 changent plusieurs points : le tableau en fin de section les liste.

### Introduction to Model Context Protocol

- Un serveur MCP prend en charge la définition et l'exécution des outils à la place de ton application. Le client MCP fait le lien entre Claude et ce serveur.
- Le SDK Python génère les schémas JSON à partir des décorateurs, des type hints et des `Field(description=...)`.
- L'Inspector sert à tester et déboguer un serveur dans le navigateur.
- Les resources exposent des données en lecture seule : directes (URI fixe) ou paramétrées (template d'URI).
- Les prompts fournissent des instructions préparées pour des workflows courants.

Le choix de la primitive dépend de qui la contrôle :

| Primitive | Contrôlée par | Dans ce projet |
| --- | --- | --- |
| Tool | Le modèle, qui décide de l'appeler | Calculs et lectures que Claude déclenche seul |
| Resource | L'application, qui l'injecte dans le contexte | Catalogue d'exercices, détail d'une séance |
| Prompt | L'utilisateur, qui le choisit (commande `/`) | Bilan hebdomadaire |

### Model Context Protocol: Advanced Topics

- **Sampling** : le serveur demande un appel au modèle via le client, donc sans clé API côté serveur.
- **Notifications de log et de progression** : retour en temps réel pendant un tool long.
- **Roots** : liste des dossiers que le serveur a le droit de toucher. Le SDK te laisse les faire respecter toi-même.
- **Messages JSON-RPC** : requête/résultat (avec `id`) et notification (sans `id`).
- **Transports** : stdio en local ; Streamable HTTP à distance ; HTTP stateless pour passer derrière un load balancer.

### Ce qui a changé depuis les cours

| Dans les cours (v1, 2025) | Aujourd'hui (SDK v2, spec 2026-07-28) |
| --- | --- |
| `from mcp.server.fastmcp import FastMCP` | `from mcp.server import MCPServer` (l'ancien import lève `ModuleNotFoundError`) |
| `get_context()` | Paramètre `ctx: Context` (`from mcp.server.mcpserver import Context`) |
| Options `host`, `port`, `stateless_http` dans le constructeur | Passées à `mcp.run(...)` |
| Toute exception levée dans un tool renvoie son message au modèle | Seules `ToolError` et `ResourceError` transmettent leur message. Les autres exceptions sont traitées comme un crash : le modèle ne voit que `Error executing tool <nom>` |
| `ctx.info()`, `ctx.debug()` (logging MCP) | Déprécié : module `logging` de Python, sur stderr |
| `ctx.elicit()`, `ctx.session.create_message()`, `list_roots()` | Ne marchent qu'en connexion legacy. Remplacés par `Resolve(...)` + `Elicit`, `Sample`, `ListRoots` |
| Handshake `initialize` + `Mcp-Session-Id` | Supprimés : chaque requête porte sa version et les capacités du client dans `_meta` |
| Serveur → client en cours de requête | Multi Round-Trip Requests (MRTR) : le serveur renvoie la question, le client rejoue l'appel avec la réponse |
| Sampling et roots | Dépréciés depuis 2026-07-28, encore fonctionnels au moins 12 mois |

La progression (`ctx.report_progress`) reste disponible. Un serveur v2 sert à la fois les clients 2026-07-28 et les clients legacy.

## Étape 1 — Setup du projet (30 min)

Crée le projet avec uv et installe le SDK v2 avec sa CLI, qui fournit `mcp run` pour lancer le serveur sous l'Inspector.

```bash
uv init onus
cd onus
uv add "mcp[cli]" httpx
uv add --dev pytest
uv run python -c "import importlib.metadata as m; print(m.version('mcp'))"   # doit afficher 2.x
```

Pas besoin de pytest-asyncio : les tests asynchrones utilisent le plugin pytest d'anyio, installé avec le SDK. C'est aussi le seul qui fonctionne avec le client MCP en fixture : pytest-asyncio ouvre et ferme une fixture asynchrone dans deux tâches différentes, ce que le SDK refuse. Si pytest-asyncio est déjà installé, retire `asyncio_mode = "auto"` de ta configuration : ce réglage lui fait prendre en charge les tests asynchrones, et les tests du serveur restent alors bloqués. Le plus simple est `uv remove --dev pytest-asyncio`.

Structure visée, à plat pour que `mcp run server.py` trouve les modules sans packaging :

```text
onus/
├── .env                 # ONUS_API_KEY=..., ONUS_API_URL=... (jamais commité)
├── .gitignore           # ajoute .env et tests/fixtures/*.json
├── pyproject.toml
├── server.py            # le serveur MCP
├── api_client.py        # client HTTP de l'API
├── analysis.py          # calculs purs (volume, 1RM), testables sans réseau
├── scripts/
│   └── capture.py       # capture des fixtures
└── tests/
    ├── fixtures/        # vraies réponses de l'API, jamais commitées
    ├── conftest.py      # fausse API + client MCP en mémoire
    ├── test_analysis.py # tests des calculs
    └── test_server.py   # tests de bout en bout du serveur
```

Si tu as créé le projet avec `uv init --package` (dossier `src/onus/`), garde ce dossier tel quel et place quand même les fichiers du tuto à la racine. `mcp run` ajoute le dossier de `server.py` au `sys.path`, et `python server.py` aussi.

Ajoute dans `pyproject.toml` la configuration pytest, pour que les tests importent les modules à la racine :

```toml
[tool.pytest.ini_options]
pythonpath = ["."]
```

Mets ta clé et l'adresse de l'API Hevy dans `.env` :

```bash
cat > .env <<'EOF'
ONUS_API_KEY=ta-cle-ici
ONUS_API_URL=https://api.hevyapp.com
EOF
echo '.env' >> .gitignore
echo 'tests/fixtures/*.json' >> .gitignore
```

Toutes les commandes de la journée passent ensuite par `uv run --env-file .env ...` : la clé n'apparaît ni dans le code ni dans l'historique du shell. Les tests, eux, n'en ont pas besoin.

**Point de contrôle :** `uv run python -c "from mcp.server import MCPServer; print(MCPServer)"` affiche la classe sans erreur.

## Étape 2 — Client HTTP et fixtures (1 h)

Le client isole tout ce qui touche à l'API : en-tête d'authentification, pagination, traduction des erreurs HTTP en messages que le modèle peut exploiter. L'API Hevy s'appelle sur `https://api.hevyapp.com` avec l'en-tête `api-key`. Le client reçoit cette adresse en paramètre : elle n'apparaît pas dans le code.

La documentation officielle de Hevy ([developers.hevy.com](https://developers.hevy.com/docs)) est une page JavaScript que je n'ai pas pu lire. Les noms de champs ci-dessous viennent de sources tierces : la première chose à faire est donc de capturer de vraies réponses.

### OnusError : une erreur que le modèle peut lire

En SDK v2, seules `ToolError` (pour un tool) et `ResourceError` (pour une resource) transmettent leur message au client. Toute autre exception est traitée comme un crash : le modèle ne reçoit que `Error executing tool <nom>`, et le message reste dans les logs du serveur. `OnusError` hérite donc des deux, pour que ses messages arrivent jusqu'au modèle depuis un tool comme depuis une resource.

### api\_client.py (fichier complet)

Le paramètre `transport` ne sert qu'aux tests : il permet de remplacer le réseau par une fausse API (`httpx.MockTransport`).

```python
"""Client asynchrone minimal pour l'API d'entraînement."""
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime

import httpx
from mcp.server.mcpserver.exceptions import ResourceError, ToolError

logger = logging.getLogger(__name__)

WORKOUTS_PAGE_SIZE = 10  # à confirmer dans la doc officielle
TEMPLATES_PAGE_SIZE = 100


class OnusError(ToolError, ResourceError):
    """Erreur prévue, dont le message est transmis au client : il doit dire quoi faire.

    ToolError pour les tools, ResourceError pour les resources. Toute autre
    exception est traitée comme un crash et son message reste côté serveur.
    """


def parse_time(value: str) -> datetime:
    """Convertit un horodatage ISO 8601 en datetime avec fuseau."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class ApiClient:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        transport: httpx.AsyncBaseTransport | None = None,  # pour les tests
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"api-key": api_key, "accept": "application/json"},
            timeout=httpx.Timeout(10.0),
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _request(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx.TimeoutException as exc:
            raise OnusError("L'API ne répond pas (délai de 10 s dépassé). Réessaie plus tard.") from exc
        except httpx.RequestError as exc:
            raise OnusError(f"API injoignable ({exc.__class__.__name__}) : vérifie ONUS_API_URL et le réseau.") from exc
        if response.status_code == 401:
            raise OnusError("Clé API refusée : vérifie ONUS_API_KEY et que l'abonnement est actif.")
        if response.status_code == 404:
            raise OnusError(f"Ressource introuvable : {path}.")
        if response.status_code == 429:
            raise OnusError("Limite de requêtes atteinte. Attends une minute avant de réessayer.")
        if response.is_error:
            raise OnusError(f"Erreur API {response.status_code} : {response.text[:200]}")
        return response.json()

    async def get_workouts(self, page: int = 1, page_size: int = WORKOUTS_PAGE_SIZE) -> dict:
        return await self._request("GET", "/v1/workouts", params={"page": page, "pageSize": page_size})

    async def get_workout(self, workout_id: str) -> dict:
        return await self._request("GET", f"/v1/workouts/{workout_id}")

    async def get_workouts_since(
        self,
        since: datetime,
        on_page: Callable[[int, int], Awaitable[None]] | None = None,
    ) -> list[dict]:
        """Parcourt les pages jusqu'à dépasser `since`.

        Suppose les séances triées de la plus récente à la plus ancienne :
        vérifie-le sur tes fixtures.
        """
        result: list[dict] = []
        page = 1
        while True:
            data = await self.get_workouts(page=page)
            workouts = data.get("workouts", [])
            page_count = data.get("page_count", page)
            if on_page is not None:
                await on_page(page, page_count)
            for workout in workouts:
                if parse_time(workout["start_time"]) < since:
                    return result
                result.append(workout)
            if not workouts or page >= page_count:
                return result
            page += 1

    async def get_all_exercise_templates(self) -> list[dict]:
        templates: list[dict] = []
        page = 1
        while True:
            data = await self._request(
                "GET", "/v1/exercise_templates", params={"page": page, "pageSize": TEMPLATES_PAGE_SIZE}
            )
            templates.extend(data.get("exercise_templates", []))
            if page >= data.get("page_count", page):
                return templates
            page += 1
```

### Capturer de vraies réponses

Crée `scripts/capture.py` pour enregistrer une page de séances et une page de modèles d'exercices dans `tests/fixtures/` :

```python
import asyncio
import json
import os
from pathlib import Path

from api_client import ApiClient


async def main() -> None:
    client = ApiClient(os.environ["ONUS_API_KEY"], os.environ["ONUS_API_URL"])
    out = Path("tests/fixtures")
    out.mkdir(parents=True, exist_ok=True)
    try:
        workouts = await client.get_workouts(page=1, page_size=5)
        (out / "workouts_page1.json").write_text(json.dumps(workouts, indent=2, ensure_ascii=False))
        templates = await client._request("GET", "/v1/exercise_templates", params={"page": 1, "pageSize": 20})
        (out / "templates_page1.json").write_text(json.dumps(templates, indent=2, ensure_ascii=False))
    finally:
        await client.aclose()


asyncio.run(main())
```

```bash
# PYTHONPATH=. pour que le script, rangé dans scripts/, importe api_client à la racine
PYTHONPATH=. uv run --env-file .env python scripts/capture.py
```

Ouvre les deux fichiers et vérifie ces points, car tout le reste du code en dépend :

- [x] Les clés de pagination s'appellent bien `page`, `page_count`, `workouts` et `exercise_templates`.
- [x] Une séance a `start_time`, `exercises[]`, et chaque exercice `exercise_template_id` et `sets[]`.
- [x] Une série a `type` (`warmup`, `normal`, `failure`, `dropset`), `weight_kg` et `reps`.
- [x] Un modèle d'exercice a `primary_muscle_group` et `secondary_muscle_groups`.
- [x] Les séances arrivent de la plus récente à la plus ancienne.
- [x] Note les valeurs réelles de groupes musculaires (ex. `chest`, `quadriceps`).

Si un nom diffère, corrige `api_client.py` maintenant, ainsi que la fausse API de l'étape 3. Les fixtures contiennent tes données personnelles : elles sont exclues du dépôt par le `.gitignore`.

### Automatiser la checklist

Une checklist se vérifie une fois. Un test se relance à chaque fois que tu recaptures les fixtures, par exemple si Hevy fait évoluer son API. Crée `tests/test_fixtures.py` : il reprend les points ci-dessus et il est ignoré (`skipped`) quand les fixtures sont absentes, par exemple sur une autre machine ou en CI.

```python
"""Les vraies réponses capturées à l'étape 2 ont-elles la forme attendue par le code ?"""
import json
from pathlib import Path

import pytest

from api_client import parse_time

FIXTURES = Path(__file__).parent / "fixtures"
WORKOUTS_FILE = FIXTURES / "workouts_page1.json"
TEMPLATES_FILE = FIXTURES / "templates_page1.json"

pytestmark = pytest.mark.skipif(
    not (WORKOUTS_FILE.exists() and TEMPLATES_FILE.exists()),
    reason="fixtures absentes : lance scripts/capture.py (étape 2)",
)

SET_TYPES = {"warmup", "normal", "failure", "dropset"}


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def test_workouts_page():
    data = load(WORKOUTS_FILE)
    assert {"page", "page_count", "workouts"} <= data.keys()
    assert data["workouts"], "aucune séance dans la capture"


def test_workout_fields():
    for workout in load(WORKOUTS_FILE)["workouts"]:
        assert {"id", "start_time", "exercises"} <= workout.keys()
        parse_time(workout["start_time"])  # lève une erreur si le format n'est pas ISO 8601
        for exercise in workout["exercises"]:
            assert {"exercise_template_id", "sets"} <= exercise.keys()
            for s in exercise["sets"]:
                assert {"type", "weight_kg", "reps"} <= s.keys()
                assert s["type"] in SET_TYPES, f"type de série inconnu : {s['type']}"


def test_workouts_are_newest_first():
    starts = [parse_time(w["start_time"]) for w in load(WORKOUTS_FILE)["workouts"]]
    assert starts == sorted(starts, reverse=True)


def test_template_fields():
    data = load(TEMPLATES_FILE)
    assert {"page", "page_count", "exercise_templates"} <= data.keys()
    for template in data["exercise_templates"]:
        assert {"id", "title", "primary_muscle_group", "secondary_muscle_groups"} <= template.keys()
```

```bash
uv run pytest -q tests/test_fixtures.py -rs   # -rs affiche la raison des tests ignorés
```

Un test rouge ici veut dire que le code s'appuie sur un champ qui n'existe pas : corrige `api_client.py` (ou `analysis.py` plus tard) et la fausse API, pas le test.

**Point de contrôle :** les deux fichiers JSON existent, les 4 tests de `test_fixtures.py` passent, et tu as noté les vrais noms de groupes musculaires.

### Questions de compréhension

1. Pourquoi `OnusError` hérite-t-elle à la fois de `ToolError` et de `ResourceError` ? Que verrait le modèle si `_request` levait un simple `RuntimeError` sur une réponse 401 ?
2. Pourquoi l'adresse de l'API est-elle un paramètre d'`ApiClient` plutôt qu'une constante du module ?
3. Pourquoi capturer de vraies réponses avant d'écrire la fausse API des tests ?

Réponses dans l'**Annexe D**.

## Étape 3 — Premier tool, tests MCP et Inspector (1 h 15)

Tu crées le squelette de `server.py` et un premier tool en lecture. Tu le testes ensuite de deux façons : avec un vrai client MCP dans pytest, puis dans l'Inspector. C'est la partie « Defining tools with MCP » et « The server inspector » du cours d'introduction.

### Squelette de server.py

Le client API est créé à la demande puis fermé à l'arrêt du serveur par le `lifespan`. Les tools ET les resources peuvent ainsi l'utiliser sans passer par le contexte. Le `lifespan` est exécuté une seule fois par processus, y compris en HTTP stateless.

```python
"""Serveur MCP Onus."""
import logging
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from analysis import summarize_workout
from api_client import ApiClient, OnusError

logger = logging.getLogger(__name__)

_client: ApiClient | None = None


def api() -> ApiClient:
    """Retourne le client API, créé au premier appel."""
    global _client
    if _client is None:
        api_key = os.environ.get("ONUS_API_KEY")
        base_url = os.environ.get("ONUS_API_URL")
        if not api_key or not base_url:
            raise OnusError("ONUS_API_KEY ou ONUS_API_URL absente de l'environnement du serveur.")
        _client = ApiClient(api_key, base_url)
    return _client


@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncIterator[None]:
    global _client
    try:
        yield
    finally:
        if _client is not None:
            await _client.aclose()
            _client = None


mcp = MCPServer("onus", lifespan=lifespan, log_level="INFO")

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=True)


@mcp.tool(annotations=READ_ONLY)
async def list_recent_workouts(
    limit: Annotated[int, Field(ge=1, le=10, description="Nombre de séances à renvoyer, les plus récentes d'abord.")] = 5,
) -> list[dict]:
    """Liste les dernières séances d'entraînement sous forme compacte : date, titre,
    durée, exercices et nombre de séries de travail. Utiliser pour une vue d'ensemble ;
    pour le détail d'une séance, lire la resource onus://workout/{workout_id}."""
    data = await api().get_workouts(page=1, page_size=limit)
    return [summarize_workout(w) for w in data.get("workouts", [])]


if __name__ == "__main__":
    mcp.run()
```

### Début de analysis.py

La sortie est volontairement compacte : le modèle n'a pas besoin de chaque série pour répondre à « qu'ai-je fait cette semaine ? ».

```python
"""Calculs purs sur les données d'entraînement : aucun appel réseau, donc testables."""
from api_client import parse_time

WORKING_SET_TYPES = {"normal", "failure", "dropset"}


def working_sets(exercise: dict) -> list[dict]:
    return [s for s in exercise.get("sets", []) if s.get("type") in WORKING_SET_TYPES]


def summarize_workout(workout: dict) -> dict:
    start = parse_time(workout["start_time"])
    end = parse_time(workout["end_time"]) if workout.get("end_time") else None
    return {
        "id": workout["id"],
        "date": start.date().isoformat(),
        "titre": workout.get("title"),
        "duree_min": round((end - start).total_seconds() / 60) if end else None,
        "exercices": [e.get("title") for e in workout.get("exercises", [])],
        "series_de_travail": sum(len(working_sets(e)) for e in workout.get("exercises", [])),
    }
```

Ce qui applique le cours :

- **Nom et description** : le nom vient de la fonction, la description de la docstring. Elle dit quand utiliser le tool et vers quoi aller ensuite : c'est ce que lit le modèle pour choisir.
- **Schéma d'entrée** : `Annotated[int, Field(ge=1, le=10, ...)]` devient `minimum`/`maximum` dans le JSON Schema. Une valeur hors bornes est rejetée avant même l'exécution.
- **Annotations** : `read_only_hint` et `open_world_hint` sont des indications pour le client, pas une sécurité.
- **Logs** : jamais de `print()` en stdio. stdout transporte le protocole ; `logging` écrit sur stderr.

### Tester avec un vrai client MCP

Le SDK fournit un client complet, `Client`. Passé directement à ton objet `mcp`, il s'y connecte en mémoire, sans sous-processus ni réseau. Associé à une fausse API, il permet de tester le serveur exactement comme Claude Code l'appellera, en quelques millisecondes.

`tests/conftest.py` contient la fausse API et trois fixtures :

- `api_calls` branche le serveur sur la fausse API et enregistre les requêtes reçues ;
- `mode` fait tourner chaque test deux fois, en client legacy puis en client 2026-07-28 ;
- `mcp_client` ouvre la connexion MCP.

```python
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
```

La ligne `monkeypatch.setattr(server, "_templates", None, raising=False)` vide entre deux tests le cache du catalogue que tu ajouteras à l'étape 4. `raising=False` lui permet de fonctionner avant que ce cache existe.

La fausse API n'a de valeur que si elle ressemble à la vraie. Ajoute ce test à la fin de `tests/test_fixtures.py` : il échoue si `conftest.py` utilise un champ absent de tes vraies réponses.

```python
def test_fake_api_uses_real_fields():
    """Les champs de la fausse API (conftest.py) existent dans les vraies réponses."""
    from conftest import TEMPLATES, WORKOUTS

    real_workout = load(WORKOUTS_FILE)["workouts"][0]
    real_template = load(TEMPLATES_FILE)["exercise_templates"][0]
    fake_workout = WORKOUTS[0]
    assert fake_workout.keys() <= real_workout.keys()
    assert fake_workout["exercises"][0].keys() <= real_workout["exercises"][0].keys()
    assert fake_workout["exercises"][0]["sets"][0].keys() <= real_workout["exercises"][0]["sets"][0].keys()
    assert TEMPLATES[0].keys() <= real_template.keys()
```

Crée `tests/test_server.py` avec les tests de l'étape 3. Tu y ajouteras ceux des étapes suivantes.

```python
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
```

```bash
uv run pytest -q
```

Ce que ces tests montrent :

- **Deux protocoles, un serveur.** `test_protocol_version` passe dans les deux modes : le client legacy fait le handshake `initialize` du cours, le client 2026-07-28 n'en fait pas. Ton code serveur ne change pas.
- **Le schéma est celui que verra le modèle.** Les bornes de `Field` sont devenues `minimum`/`maximum`.
- **La sortie structurée.** Un tool qui retourne une liste produit `structured_content` sous la forme `{"result": [...]}`, en plus du texte.
- **La validation passe avant ton code.** Avec `limit = 50`, la fausse API n'a reçu aucune requête.

### Tester dans l'Inspector

L'Inspector complète les tests : il montre les messages JSON-RPC et te fait voir le serveur avec tes vraies données.

L'Inspector v2 ne transmet pas son environnement au serveur qu'il lance en stdio : il ne garde que quelques variables de base (`HOME`, `PATH`…). `uv run --env-file .env mcp dev server.py` ne suffit donc pas, car `ONUS_API_KEY` et `ONUS_API_URL` n'arrivent pas jusqu'au serveur. Et comme `mcp dev` ouvre une session en lecture seule, l'interface ne permet pas de les ajouter. Lance plutôt l'Inspector toi-même, depuis la racine du projet, en lui passant les variables avec `-e` :

```bash
set -a; source .env; set +a
npx @modelcontextprotocol/inspector \
  -e ONUS_API_KEY="$ONUS_API_KEY" -e ONUS_API_URL="$ONUS_API_URL" \
  uv run mcp run server.py
```

La commande lance le serveur en stdio sous l'Inspector (il faut `npx` dans le PATH). Dans le navigateur :

1. Active l'interrupteur du serveur pour le connecter.
2. Onglet **Tools** → **List Tools** : vérifie le schéma de `list_recent_workouts` (bornes, description).
3. Lance-le avec `limit = 3`, puis essaie de saisir `limit = 50` : l'Inspector lit les bornes du schéma et ramène la valeur à 10 avant d'envoyer l'appel. C'est le test `test_limit_out_of_bounds_is_rejected` qui vérifie que le serveur rejette, lui aussi, une valeur hors bornes.
4. Relance l'Inspector sans `-e ONUS_API_KEY=…` : le message d'erreur doit dire quoi faire.
5. Ouvre l'historique des messages pour voir les requêtes `tools/list` et `tools/call` en JSON-RPC.

**Point de contrôle :** les 13 tests passent (4 tests × 2 modes dans `test_server.py`, 5 dans `test_fixtures.py`, ignorés si tu n'as pas de fixtures), et le tool renvoie tes vraies séances dans l'Inspector.

### Questions de compréhension

1. Dans `list_recent_workouts`, qu'est-ce que le modèle lit, et qu'est-ce qu'il ne voit jamais ?
2. Avec `limit = 50`, la fausse API ne reçoit aucune requête. Qui rejette l'appel, et à quel moment ?
3. Pourquoi un `print()` casse-t-il un serveur stdio ?
4. Pourquoi tester avec `Client(server.mcp)` plutôt qu'en appelant directement `await list_recent_workouts(3)` ?

Réponses dans l'**Annexe D**.

## Étape 4 — Exercice : volume pondéré et progression (1 h 45)

C'est le cœur du projet et ce que les MCP Hevy communautaires ne font pas. Le calcul est fait côté serveur, et seul le résumé entre dans le contexte de Claude. C'est le même principe d'efficacité que le Code Mode, sans son coût.

Cette étape est un exercice : tu écris les calculs puis les deux tools à partir des squelettes, et les tests te disent quand c'est juste. Les solutions sont dans l'**Annexe A**.

### Règles de calcul

- Une série de travail (`normal`, `failure`, `dropset`) compte 1 pour le muscle principal du modèle d'exercice.
- Elle compte 0,5 pour chaque muscle secondaire.
- Les séries `warmup` sont exclues.
- Le 1RM estimé utilise la formule d'Epley.

```latex
1RM = charge \times \left(1 + \frac{reps}{30}\right)
```

Compter une dropset comme une série de travail est un choix. Change `WORKING_SET_TYPES` si tu comptes autrement.

### Exercice 4.1 — Les calculs dans analysis.py

Ajoute en haut de `analysis.py` l'import et la constante :

```python
from collections import defaultdict

SYNERGIST_WEIGHT = 0.5
```

Puis complète ces trois fonctions à la fin du fichier :

```python
def weighted_volume(
    workouts: list[dict],
    templates_by_id: dict[str, dict],
    synergist_weight: float = SYNERGIST_WEIGHT,
) -> dict[str, float]:
    """Séries pondérées par groupe musculaire, triées de la plus grande à la plus petite.

    Un exercice dont le modèle est absent de templates_by_id compte ses séries
    sous la clé "(exercice inconnu)", sans pondération.
    """
    raise NotImplementedError


def epley_1rm(weight_kg: float, reps: int) -> float:
    """1RM estimé par la formule d'Epley."""
    raise NotImplementedError


def progression(workouts: list[dict], template_ids: set[str]) -> list[dict]:
    """Meilleure série (par 1RM estimé) de chaque séance, de la plus ancienne à la plus récente.

    Ne retient que les exercices dont l'exercise_template_id est dans template_ids,
    et que les séries de travail avec une charge et des répétitions. Chaque point a
    la forme :
    {"date": "2026-12-01", "exercice": "Bench Press", "meilleure_serie": "60 kg x 8",
     "1rm_estime_kg": 76.0, "series_de_travail": 2}
    """
    raise NotImplementedError
```

Indices :

- Réutilise `working_sets` : il exclut déjà les échauffements.
- Un `defaultdict(float)` évite de tester si un muscle est déjà présent.
- Pour trier un dictionnaire par valeur décroissante : `dict(sorted(d.items(), key=lambda item: -item[1]))`.
- Pour le tri chronologique, compare des dates avec `parse_time`, pas des chaînes : deux formats ou fuseaux différents fausseraient l'ordre.
- `max(series, key=...)` trouve la meilleure série en une ligne.

Les tests de `tests/test_analysis.py` utilisent des données écrites à la main, donc stables et sans réseau. Remplace les noms de muscles par ceux relevés dans tes fixtures.

```python
from analysis import epley_1rm, progression, weighted_volume

TEMPLATES = {
    "BENCH": {"id": "BENCH", "title": "Bench Press", "primary_muscle_group": "chest",
              "secondary_muscle_groups": ["triceps", "shoulders"]},
    "ROW": {"id": "ROW", "title": "Seated Row", "primary_muscle_group": "upper_back",
            "secondary_muscle_groups": ["biceps"]},
}

WORKOUTS = [
    {"id": "w2", "start_time": "2026-12-03T18:00:00Z", "exercises": [
        {"exercise_template_id": "BENCH", "title": "Bench Press", "sets": [
            {"type": "normal", "weight_kg": 62.5, "reps": 8}]},
    ]},
    {"id": "w1", "start_time": "2026-12-01T18:00:00Z", "exercises": [
        {"exercise_template_id": "BENCH", "title": "Bench Press", "sets": [
            {"type": "warmup", "weight_kg": 40, "reps": 10},
            {"type": "normal", "weight_kg": 60, "reps": 8},
            {"type": "normal", "weight_kg": 60, "reps": 7}]},
        {"exercise_template_id": "ROW", "title": "Seated Row", "sets": [
            {"type": "normal", "weight_kg": 50, "reps": 10}]},
    ]},
]


def test_weighted_volume_excludes_warmups_and_halves_synergists():
    assert weighted_volume(WORKOUTS, TEMPLATES) == {
        "chest": 3, "triceps": 1.5, "shoulders": 1.5, "upper_back": 1, "biceps": 0.5,
    }


def test_unknown_template_is_reported():
    assert weighted_volume(WORKOUTS, {}) == {"(exercice inconnu)": 4}


def test_epley():
    assert round(epley_1rm(100, 5), 1) == 116.7


def test_progression_is_chronological():
    points = progression(WORKOUTS, {"BENCH"})
    assert [p["date"] for p in points] == ["2026-12-01", "2026-12-03"]
    assert points[0]["meilleure_serie"] == "60 kg x 8"
```

```bash
uv run pytest -q tests/test_analysis.py
```

### Exercice 4.2 — Les deux tools dans server.py

Le code d'infrastructure est fourni. Complète les imports en haut de `server.py` :

```python
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any

from mcp.server.mcpserver import Context

from analysis import progression, summarize_workout, weighted_volume
```

La ligne `typing` remplace celle de l'étape 3, et la ligne `analysis` remplace l'import `from analysis import summarize_workout`.

Ajoute ensuite ce cache sous la fonction `api()` :

```python
TEMPLATES_TTL_S = 24 * 3600
_templates: dict[str, dict] | None = None
_templates_loaded_at = 0.0


async def templates_by_id() -> dict[str, dict]:
    """Catalogue d'exercices indexé par id, rechargé toutes les 24 h."""
    global _templates, _templates_loaded_at
    if _templates is None or time.monotonic() - _templates_loaded_at > TEMPLATES_TTL_S:
        items = await api().get_all_exercise_templates()
        _templates = {t["id"]: t for t in items}
        _templates_loaded_at = time.monotonic()
        logger.info("Catalogue chargé : %d exercices", len(_templates))
    return _templates
```

Puis écris les deux tools sous `list_recent_workouts`, à partir de ces squelettes. Ils reçoivent `ctx: Context` pour envoyer la progression page par page : c'est le module « Log and progress notifications » du cours avancé.

Les deux tools commencent de la même façon : lire les séances des N dernières semaines en notifiant la progression. Écris cette partie une seule fois, dans une fonction interne placée sous `READ_ONLY` (sans décorateur `@mcp.tool`, donc invisible pour le modèle) :

```python
async def _workouts_since(ctx: Context, weeks: int) -> tuple[datetime, list[dict]]:
    """Séances des N dernières semaines, en notifiant le client après chaque page lue."""
    raise NotImplementedError
```

```python
@mcp.tool(annotations=READ_ONLY)
async def weekly_volume(
    ctx: Context,
    weeks: Annotated[int, Field(ge=1, le=12, description="Nombre de semaines glissantes à analyser.")] = 4,
) -> dict[str, Any]:
    """Volume d'entraînement par groupe musculaire sur les N dernières semaines.
    Méthode pondérée : une série de travail compte 1 pour le muscle principal et
    0,5 pour chaque muscle secondaire ; échauffements exclus. Renvoie le total et
    la moyenne par semaine. Préférer ce tool à la lecture des séances une par une."""
    # Résultat attendu :
    # {"periode": {"depuis": "2026-11-10", "semaines": 4},
    #  "seances": 10,
    #  "series_ponderees_total": {"chest": 30.0, ...},
    #  "series_ponderees_par_semaine": {"chest": 7.5, ...}}   # arrondi à 0,1
    raise NotImplementedError


@mcp.tool(annotations=READ_ONLY)
async def exercise_progress(
    ctx: Context,
    exercise: Annotated[str, Field(description="Nom ou partie du nom de l'exercice, ex. « Leg Press ».")],
    weeks: Annotated[int, Field(ge=1, le=26, description="Nombre de semaines à analyser.")] = 8,
) -> dict[str, Any]:
    """Évolution d'un exercice : meilleure série et 1RM estimé (Epley) à chaque
    séance, de la plus ancienne à la plus récente."""
    # Résultat attendu :
    # {"exercices_retenus": ["Développé Couché (Barre)"], "points": [...]}   # points = progression(...)
    # Recherche dans les titres du catalogue (anglais) ET dans ceux des séances (ta langue)
    # Aucun exercice trouvé  -> OnusError qui renvoie vers onus://exercise-templates
    # Plus de 5 exercices    -> OnusError qui demande de préciser, avec quelques exemples
    raise NotImplementedError
```

Indices :

- La date de début : `datetime.now(timezone.utc) - timedelta(weeks=weeks)`.
- `api().get_workouts_since(since, on_page=...)` appelle `on_page(page, page_count)` après chaque page. Définis dans `_workouts_since` une petite fonction `async def on_page(page, page_count)` qui appelle `await ctx.report_progress(page, total=page_count, message=...)`.
- Le catalogue Hevy est en anglais (« Bench Press (Barbell) »), mais tes séances portent les noms dans ta langue (« Développé Couché (Barre) »), et c'est ce nom que le modèle passera. Lis donc les séances d'abord, construis deux dictionnaires `id → titre` (un pour le catalogue, un pour les séances), puis compare `exercise.lower()` aux deux, en minuscules aussi. Affiche de préférence le nom vu dans les séances.
- Contrepartie : une demande trop vague n'échoue qu'après la lecture des séances, et un exercice absent de la période n'est trouvé que par son nom anglais.
- Lève une `OnusError` (pas une autre exception) quand le modèle doit corriger sa demande : c'est la seule façon de lui transmettre le message.

Deux choses à remarquer dans les signatures :

- **`ctx` n'apparaît pas dans le schéma** vu par le modèle : le SDK l'injecte.
- **`-> dict[str, Any]` et non `-> dict`.** Avec `dict[str, Any]`, le SDK publie un schéma de sortie et renvoie le résultat dans `structured_content`. Avec un `dict` nu, le résultat n'existe qu'en texte JSON.

Ajoute ces tests à la fin de `tests/test_server.py`. Les valeurs attendues découlent de la fausse API : une séance tous les 3 jours, 3 séries de bench et 2 de squat par séance.

```python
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
```

Le dernier test s'appuie sur la fausse API de l'étape 3, où le squat porte un titre localisé (« Squat (Barre) ») différent de celui du catalogue (« Squat (Barbell) »), comme dans Hevy. L'avant-dernier test vérifie ce que voit le modèle en cas d'erreur : un résultat `is_error` dont le texte contient ton message, préfixé par `Error executing tool <nom>:`. Remplace temporairement ton `OnusError` par un `ValueError` et relance-le : le message disparaît, il ne reste que `Error executing tool exercise_progress`.

**Point de contrôle :** `uv run pytest -q` passe en entier. Dans l'Inspector, `weekly_volume` avec `weeks = 4` affiche la progression puis un volume cohérent avec ton programme réel.

### Questions de compréhension

1. Pourquoi calculer le volume dans le serveur plutôt que laisser Claude lire les séances et faire le calcul ?
2. Que verrait le modèle si `summarize_workout` levait une `KeyError` parce qu'un champ manque ? Faut-il pour autant transformer toutes les exceptions en `OnusError` ?
3. `weekly_volume` compte sur des semaines glissantes. Si tu demandes à Claude « mon volume de cette semaine » un mercredi, que calcule `weeks=1` ?
4. Les notifications de progression entrent-elles dans le contexte du modèle ?

Réponses dans l'**Annexe D**.

## Étape 5 — Resources directes et paramétrées (25 min)

Une resource est contrôlée par l'application : c'est le client ou toi qui décidez de l'injecter dans le contexte, pas le modèle. Elle convient aux données de référence en lecture seule. Le cours distingue :

- la **resource directe**, à URI fixe ;
- la **resource paramétrée** (template), dont l'URI contient des variables.

Ajoute dans `server.py` :

```python
@mcp.resource("onus://exercise-templates", mime_type="application/json")
async def exercise_templates() -> dict:
    """Catalogue des exercices (intégrés et personnalisés) avec leurs groupes
    musculaires. Sert à trouver un exercise_template_id."""
    templates = await templates_by_id()
    return {
        "exercices": [
            {
                "id": t["id"],
                "titre": t["title"],
                "principal": t.get("primary_muscle_group"),
                "secondaires": t.get("secondary_muscle_groups", []),
                "type": t.get("type"),
            }
            for t in templates.values()
        ]
    }


@mcp.resource("onus://workout/{workout_id}", mime_type="application/json")
async def workout_detail(workout_id: str) -> dict:
    """Détail complet d'une séance : exercices et séries."""
    return await api().get_workout(workout_id)
```

Points à retenir :

- `mime_type` vaut `text/plain` par défaut et n'est jamais déduit. Pour du JSON, passe `application/json` et retourne un `dict` : le SDK le sérialise, y compris pour un template.
- La variable `{workout_id}` de l'URI doit porter exactement le nom du paramètre de la fonction.
- Une `OnusError` levée dans une resource (un id inconnu, par exemple) arrive au client comme erreur de protocole avec ton message, grâce à l'héritage de `ResourceError`. Contrairement à un tool, une resource n'a pas de résultat `is_error` : le client reçoit une exception.
- Les deux resources réutilisent le cache et le client de l'étape 4 : aucune duplication.

Ajoute ces tests :

```python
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
```

**Dans l'Inspector :** onglet **Resources**. La resource directe apparaît dans la liste ; le template apparaît dans **Resource Templates**. Lis `onus://workout/<un id copié depuis list_recent_workouts>`.

**Point de contrôle :** les tests passent et les deux resources se lisent dans l'Inspector.

## Étape 6 — Prompt de bilan hebdomadaire (20 min)

Un prompt est contrôlé par l'utilisateur. Dans Claude Code, il apparaît comme une commande `/` que tu choisis explicitement. Il sert à encoder un workflow que tu répètes, ici le bilan de la semaine.

```python
@mcp.prompt(title="Bilan hebdomadaire")
def weekly_review(
    semaines: Annotated[str, Field(description="Nombre de semaines à analyser, ex. 1")] = "1",
    objectif: Annotated[str, Field(description="Objectif prioritaire, ex. hypertrophie")] = "hypertrophie",
) -> str:
    """Bilan d'entraînement guidé à partir des données de séances."""
    return f"""Fais le bilan de mes {semaines} dernière(s) semaine(s) d'entraînement. Objectif : {objectif}.

1. Appelle list_recent_workouts pour voir les séances.
2. Appelle weekly_volume avec weeks={semaines}.
3. Présente un tableau du volume pondéré par groupe musculaire, en séries par semaine.
4. Compare avec mes cibles de volume. Si tu ne les connais pas, demande-les-moi au lieu de les inventer.
5. Propose au plus trois ajustements concrets pour la semaine suivante."""
```

Points à retenir :

- Les arguments d'un prompt sont transmis en chaînes par le protocole, d'où `str` plutôt que `int`.
- Un paramètre sans valeur par défaut devient un argument obligatoire.
- Le prompt orchestre les tools sans dupliquer leur logique : il dit à Claude quoi appeler et dans quel ordre.
- Pour un échange multi-messages, retourne `list[Message]` avec `UserMessage` et `AssistantMessage` (`from mcp.server.mcpserver import ...`).

Ajoute ce test :

```python
async def test_weekly_review_prompt(mcp_client):
    prompt = await mcp_client.get_prompt("weekly_review", {"semaines": "2"})
    assert "weeks=2" in prompt.messages[0].content.text
```

**Dans l'Inspector :** onglet **Prompts** → `weekly_review` → renseigne les arguments et vérifie le texte généré.

**Point de contrôle :** le test passe et le prompt apparaît avec ses deux arguments optionnels.

### Questions de compréhension (étapes 5 et 6)

1. Pourquoi le catalogue d'exercices est-il une resource et pas un tool ?
2. Une `OnusError` dans un tool donne un résultat `is_error` ; dans une resource, une exception côté client. Pourquoi cette différence ?
3. Le prompt `weekly_review` et le tool `volume_vs_targets` (étape 7.5) répondent tous deux à « suis-je dans mes cibles ? ». Qui déclenche chacun, et lequel fonctionne avec n'importe quel client ?

Réponses dans l'**Annexe D**.

## Étape 7 — Sujets avancés (1 h 15)

Cette étape reprend les modules du cours « Advanced Topics ». Les blocs 7.1 à 7.5 sont à faire ; le 7.5 est un exercice. Le 7.6 (sampling et roots) est surtout là pour la compréhension : ces deux mécanismes sont dépréciés depuis la spec 2026-07-28.

### 7.1 Progression (déjà en place)

`weekly_volume` et `exercise_progress` envoient déjà `ctx.report_progress(progress, total=..., message=...)`. La valeur `progress` doit augmenter à chaque envoi, ce que garantit le numéro de page. `test_weekly_volume_reports_progress` le vérifie déjà dans les deux modes.

Dans l'Inspector, lance `weekly_volume` avec `weeks = 12` et observe les notifications de progression dans l'historique. Ce sont des **notifications** : des messages JSON-RPC sans `id`, donc sans réponse attendue.

### 7.2 Logging

Le logging MCP (`ctx.info()`, `ctx.debug()`) que montre le cours est déprécié et n'est pas remplacé : l'appeler émet un `MCPDeprecationWarning`. Utilise le module `logging` déjà en place :

- `MCPServer("onus", log_level="DEBUG")` monte le niveau, sur stderr.
- Les logs n'atteignent jamais le modèle : seule la valeur retournée lui parvient.
- Pour stdio, ne jamais utiliser `print()` : il écrit sur stdout, le canal du protocole.

Ajoute un log au début de `_request` dans `api_client.py` (le `logger` y est déjà déclaré) :

```python
        logger.debug("%s %s %s", method, path, kwargs.get("params", ""))
```

Vérifie qu'il sort sur la console de l'Inspector, pas dans les réponses.

### 7.3 Messages et protocole

Dans l'historique de l'Inspector, retrouve les éléments du module « JSON message types » :

- une paire requête/résultat `tools/call` (même `id`) ;
- une notification de progression (sans `id`) ;
- le début de connexion.

Le cours décrit le handshake `initialize` / `initialized`. Avec un client 2026-07-28, il n'existe plus : la version et les capacités du client voyagent dans `_meta` à chaque requête, et `server/discover` sert à découvrir le serveur. Note ce que l'Inspector affiche : il te dit quelle version de protocole il négocie. Tes tests, eux, couvrent déjà les deux cas grâce à la fixture `mode`.

### 7.4 Transport Streamable HTTP

Remplace le bloc final de `server.py` pour choisir le transport par variable d'environnement :

```python
if __name__ == "__main__":
    if os.environ.get("MCP_TRANSPORT") == "streamable-http":
        mcp.run(
            transport="streamable-http",
            port=int(os.environ.get("MCP_PORT", "8000")),
            stateless_http=True,
        )
    else:
        mcp.run()
```

```bash
MCP_TRANSPORT=streamable-http uv run --env-file .env python server.py
# le serveur écoute sur http://127.0.0.1:8000/mcp
```

`mcp run server.py` (lancé par l'Inspector à l'étape 3) n'utilise pas ce bloc : il importe le module et lance `mcp.run()` en stdio. Pour tester le HTTP, lance le serveur comme ci-dessus, puis connecte l'Inspector (`npx @modelcontextprotocol/inspector`) en mode Streamable HTTP sur cette URL. Le `Client` de tes tests accepte aussi une URL : `Client("http://127.0.0.1:8000/mcp")`. Ce qu'il faut retenir du cours :

- **stdio** : un processus par client, local. C'est le bon choix pour un usage personnel dans Claude Code.
- **Streamable HTTP** : un serveur pour plusieurs clients, à distance. Il faudra alors une authentification avant de l'exposer, par exemple sur ton Coolify.
- **`stateless_http=True`** : un transport neuf par requête, sans suivi de session. Ton serveur ne garde aucun état par client, à part le cache du catalogue, partagé et reconstructible. Il passe donc derrière un load balancer.
- **`json_response=True`** : une réponse JSON unique au lieu d'un flux SSE. Les tools qui rappellent le client en cours de requête lèvent alors `NoBackChannelError`.

### 7.5 Exercice — Demander ses cibles à l'utilisateur (Resolve + Elicit)

Le prompt `weekly_review` demande à Claude de te réclamer tes cibles de volume. L'elicitation permet au **serveur** de les demander lui-même, par un formulaire que le client t'affiche pendant l'appel du tool.

Le cours montre `ctx.elicit()`. En v2, cet appel ne fonctionne qu'avec un client legacy. La méthode qui marche partout est un *resolver* déclaré dans la signature du tool :

- un paramètre annoté `Annotated[T, Resolve(fonction)]` n'est pas fourni par le modèle : le SDK appelle `fonction` avant le corps du tool ;
- si la fonction renvoie `Elicit(message, Modele)`, le SDK pose la question à l'utilisateur et injecte sa réponse ;
- sur une connexion legacy, le SDK envoie la question en cours de requête ; en 2026-07-28 (MRTR), il renvoie la question au client, qui rejoue l'appel avec la réponse. Le resolver est alors exécuté à nouveau : il doit toujours poser la même question.

Avec l'annotation `ElicitationResult[Modele]`, le tool reçoit l'une des trois issues : `AcceptedElicitation` (avec `.data`), `DeclinedElicitation` ou `CancelledElicitation`. Avec `Modele` seul, un refus annule l'appel.

Ajoute le modèle du formulaire et son resolver. Les deux lignes d'import remplacent celles de `mcp.server.mcpserver` et de `pydantic` déjà présentes. Le schéma d'un formulaire d'elicitation ne contient que des champs simples (nombres, chaînes, booléens, énumérations).

```python
from mcp.server.mcpserver import AcceptedElicitation, Context, Elicit, ElicitationResult, Resolve
from pydantic import BaseModel, Field


class VolumeTargets(BaseModel):
    minimum: int = Field(ge=0, le=40, description="Séries par muscle et par semaine, au minimum")
    maximum: int = Field(ge=1, le=40, description="Séries par muscle et par semaine, au maximum")


async def ask_targets() -> Elicit[VolumeTargets]:
    # Toujours la même question : en mode 2026-07-28, le resolver est rejoué à chaque aller-retour.
    return Elicit("Quelles sont tes cibles de volume, en séries par muscle et par semaine ?", VolumeTargets)
```

Puis écris le tool à partir de ce squelette :

```python
@mcp.tool(annotations=READ_ONLY)
async def volume_vs_targets(
    ctx: Context,
    targets: Annotated[ElicitationResult[VolumeTargets], Resolve(ask_targets)],
    weeks: Annotated[int, Field(ge=1, le=12, description="Nombre de semaines glissantes à analyser.")] = 4,
) -> dict[str, Any]:
    """Compare le volume pondéré par muscle aux cibles de l'utilisateur, qui lui sont
    demandées pendant l'appel. Renvoie, pour chaque muscle travaillé, les séries par
    semaine et un statut : sous la cible, dans la cible ou au-dessus."""
    # Résultat attendu :
    # {"cibles": {"minimum": 10, "maximum": 20},
    #  "muscles": {"chest": {"series_par_semaine": 9.0, "statut": "sous la cible"}, ...}}
    # Refus ou annulation      -> OnusError qui propose d'utiliser weekly_volume
    # minimum > maximum        -> OnusError qui demande de redemander les cibles
    raise NotImplementedError
```

Indices :

- `isinstance(targets, AcceptedElicitation)` distingue l'acceptation des deux autres issues.
- Un tool décoré reste une fonction Python ordinaire : `await weekly_volume(ctx, weeks)` réutilise tout le calcul.
- Les trois statuts attendus par les tests sont exactement `"sous la cible"`, `"dans la cible"` et `"au-dessus"`.

Ajoute ces tests. Le client de test reçoit un `elicitation_callback` qui joue le rôle de l'utilisateur :

```python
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
```

`test_volume_vs_targets_asks_then_compares` vérifie que la question n'est posée qu'une fois, y compris en MRTR, où l'appel est pourtant rejoué. La solution est dans l'**Annexe B**.

Claude Code gère l'elicitation : il affiche le formulaire dans le terminal pendant l'appel (tu le verras à l'étape 8). D'autres clients MCP ne la gèrent pas ; pour eux, le prompt `weekly_review` reste la solution portable.

### 7.6 Sampling et roots (compréhension)

**Sampling.** Le serveur demande une génération au modèle du client, sans clé Anthropic côté serveur. En v2, c'est le même mécanisme que l'exercice 7.5 : un resolver qui retourne `Sample([...], max_tokens=...)`, injecté via `Annotated[CreateMessageResult, Resolve(...)]`. Les imports sont `from mcp.server.mcpserver import Sample` et `from mcp.types import CreateMessageResult, SamplingMessage, TextContent`. Exercice facultatif : un tool `coach_comment(resume: str)` qui demande deux phrases de commentaire au modèle, testé avec le `sampling_callback` du `Client`. Il faut que le client déclare la capacité `sampling`, sinon l'erreur `-32021` (capacité client requise manquante) est renvoyée. Dans ce projet, le prompt `weekly_review` donne le même résultat plus simplement.

**Roots.** Ils indiquent au serveur les dossiers qu'il peut manipuler. Ils concernent les serveurs qui lisent des fichiers, pas une API comme celle de Hevy. La doc v2 les présente comme une indication, pas comme un contrôle d'accès : c'est à toi de les faire respecter. Retiens-les pour ton projet d'analyse d'export Gmail.

**Point de contrôle :** tous les tests passent, le serveur tourne en stdio et en HTTP, et tu sais expliquer ce que MRTR change par rapport au cours.

### Questions de compréhension

1. Pourquoi le resolver `ask_targets` doit-il toujours poser la même question ? Que se passerait-il en mode 2026-07-28 si le message contenait l'heure courante ?
2. Pourquoi `targets` n'apparaît-il pas dans le schéma du tool, et quel serait le risque s'il y apparaissait ?
3. Pourquoi ce serveur peut-il tourner en `stateless_http=True` derrière un load balancer ? Quelle donnée reste en mémoire, et pourquoi n'est-ce pas un problème ?
4. Un `logger.debug(...)` dans `_request` et un `ctx.report_progress(...)` : qui voit chacun des deux ?

Réponses dans l'**Annexe D**.

## Étape 8 — Brancher dans Claude Code et tester (30 min)

Enregistre le serveur stdio dans Claude Code. Les options de Claude (`--transport`, `--env`, `--scope`) vont avant le nom ; tout ce qui suit `--` est la commande du serveur.

```bash
claude mcp add --transport stdio --scope user onus \
  -- uv run --directory /chemin/absolu/onus --env-file /chemin/absolu/onus/.env python server.py
```

- `--scope user` rend le serveur disponible dans tous tes projets. Sans cette option, il n'est actif que dans le dossier courant.
- La clé reste dans `.env` au lieu de passer par `--env ONUS_API_KEY=...`, qui l'enregistrerait dans la configuration et l'historique du shell.

Pour la version HTTP de l'étape 7.4, serveur lancé :

```bash
claude mcp add --transport http onus-http http://127.0.0.1:8000/mcp
```

Dans Claude Code, tape `/mcp` pour voir l'état de la connexion et la liste des tools.

### Scénario de test de bout en bout

- [ ] « Qu'est-ce que j'ai fait à la salle cette semaine ? » → Claude appelle `list_recent_workouts`.
- [ ] « Mon volume par muscle sur 4 semaines ? » → un seul appel à `weekly_volume`, pas une série de lectures de séances.
- [ ] « Comment progresse mon leg press depuis 2 mois ? » → `exercise_progress`.
- [ ] « Mon volume est-il dans mes cibles ? » → `volume_vs_targets` ; Claude Code t'affiche le formulaire de cibles dans le terminal. Réponds, puis recommence en refusant : Claude doit se rabattre sur `weekly_volume`.
- [ ] Lance le prompt par sa commande `/mcp__onus__weekly_review 2 force` (arguments séparés par des espaces, dans l'ordre `semaines` puis `objectif`) et vérifie qu'il te demande tes cibles au lieu de les inventer.
- [ ] Tape `@onus:onus://exercise-templates` dans un message pour injecter la resource.

### Mesurer l'intérêt des tools agrégés

Tu compares deux sessions qui répondent à la même question, l'une sans les tools agrégés, l'autre avec. Démarre chaque session à neuf dans le même dossier, pour partir du même contexte.

**Session A, sans les tools agrégés.** `--disallowedTools` retire des tools pour la durée de la session :

```bash
claude --disallowedTools "mcp__onus__weekly_volume" "mcp__onus__volume_vs_targets" "mcp__onus__exercise_progress"
```

Pose la question « Calcule mon volume par groupe musculaire sur les 4 dernières semaines, en comptant 1 série pour le muscle principal et 0,5 pour les secondaires. » Claude doit alors passer par `list_recent_workouts`, les resources de séance et le catalogue. Note le nombre d'appels et le résultat, puis tape `/context`.

**Session B, avec.** Relance `claude` sans option et pose la même question. Claude doit appeler `weekly_volume` une seule fois. Tape `/context`.

Reporte les chiffres :

| | Session A (sans tools agrégés) | Session B (`weekly_volume`) |
| --- | --- | --- |
| Appels MCP | | |
| Tokens des messages (`/context`) | | |
| Total du contexte (`/context`) | | |
| Résultat juste ? (compare à `test_weekly_volume` ou à ton calcul) | | |

Pour interdire durablement un tool plutôt que session par session, ajoute une règle dans `.claude/settings.json` (ou via `/permissions`) :

```json
{ "permissions": { "deny": ["mcp__onus__weekly_volume"] } }
```

`mcp__onus__*` interdit tous les tools du serveur.

Deux choses à savoir pour lire le résultat :

- **Les définitions de tools ne coûtent presque rien.** Claude Code charge les tools MCP à la demande (tool search, actif par défaut) : `/context` les marque comme différés. L'écart vient donc des **résultats** que les tools renvoient : le détail de chaque séance d'un côté, un résumé de quelques lignes de l'autre.
- **La justesse compte autant que les tokens.** En session A, Claude additionne lui-même des dizaines de séries : vérifie son total. C'est le problème que le Code Mode traite à grande échelle, et que ton serveur règle pour ce cas précis.

**Point de contrôle final :** les six cases sont cochées et le tableau est rempli.

## Pour aller plus loin

- **Déploiement** : servir la version HTTP sur ton VPS via Coolify, avec une authentification devant (la spec durcit l'OAuth en 2026-07-28).
- **Notifications de changement** : appeler `ctx.notify_resource_updated("onus://exercise-templates")` quand le cache est rechargé.
- **Sampling** : écrire le tool `coach_comment` de l'étape 7.6 et son test avec `sampling_callback`.
- **Comparaison** : après coup seulement, lire le code de [chrisdoc/hevy-mcp](https://github.com/chrisdoc/hevy-mcp) et comparer les choix de conception.

## Annexe A — Solutions de l'étape 4

### Exercice 4.1 : analysis.py

```python
def weighted_volume(
    workouts: list[dict],
    templates_by_id: dict[str, dict],
    synergist_weight: float = SYNERGIST_WEIGHT,
) -> dict[str, float]:
    """Séries pondérées par groupe musculaire, triées de la plus grande à la plus petite.

    Un exercice dont le modèle est absent de templates_by_id compte ses séries
    sous la clé "(exercice inconnu)", sans pondération.
    """
    # defaultdict(float) : un muscle absent vaut 0.0, on peut donc faire += directement
    # sans tester s'il est déjà présent.
    totals: dict[str, float] = defaultdict(float)
    for workout in workouts:
        for exercise in workout.get("exercises", []):
            # working_sets exclut déjà les échauffements (type "warmup").
            n_sets = len(working_sets(exercise))
            if n_sets == 0:
                continue
            # .get() plutôt que [...] : un exercice sans id ne fait pas planter le calcul,
            # il finit simplement dans "(exercice inconnu)".
            template = templates_by_id.get(exercise.get("exercise_template_id"))
            if template is None:
                # Modèle introuvable (catalogue incomplet, exercice personnalisé supprimé...) :
                # on le signale au lieu de perdre ses séries en silence.
                totals["(exercice inconnu)"] += n_sets
                continue
            # Muscle principal : chaque série compte 1.
            totals[template["primary_muscle_group"]] += n_sets
            # Muscles secondaires : chaque série compte synergist_weight (0,5 par défaut).
            # `or []` couvre le cas où l'API renvoie null au lieu d'une liste vide.
            for muscle in template.get("secondary_muscle_groups") or []:
                totals[muscle] += n_sets * synergist_weight
    # Tri par valeur décroissante : les muscles les plus travaillés en premier. Les
    # dictionnaires Python gardent l'ordre d'insertion, donc le JSON renvoyé au modèle aussi.
    return dict(sorted(totals.items(), key=lambda item: -item[1]))


def epley_1rm(weight_kg: float, reps: int) -> float:
    """1RM estimé par la formule d'Epley."""
    # Exemple : 100 kg x 5 -> 100 x (1 + 5/30) = 116,7 kg.
    return weight_kg * (1 + reps / 30)


def progression(workouts: list[dict], template_ids: set[str]) -> list[dict]:
    """Meilleure série (par 1RM estimé) de chaque séance, de la plus ancienne à la plus récente.

    Ne retient que les exercices dont l'exercise_template_id est dans template_ids,
    et que les séries de travail avec une charge et des répétitions. Chaque point a
    la forme :
    {"date": "2026-12-01", "exercice": "Bench Press", "meilleure_serie": "60 kg x 8",
     "1rm_estime_kg": 76.0, "series_de_travail": 2}
    """
    points = []
    # L'API renvoie les séances de la plus récente à la plus ancienne : on les remet dans
    # l'ordre chronologique. On trie sur des dates parsées, pas sur les chaînes : deux
    # formats ou fuseaux horaires différents fausseraient un tri alphabétique.
    for workout in sorted(workouts, key=lambda w: parse_time(w["start_time"])):
        for exercise in workout.get("exercises", []):
            if exercise.get("exercise_template_id") not in template_ids:
                continue
            sets = working_sets(exercise)
            # Une série sans charge (poids du corps) ou sans répétitions (gainage, cardio)
            # n'a pas de 1RM : on l'écarte. `s.get(...)` est faux pour None comme pour 0.
            loaded = [s for s in sets if s.get("weight_kg") and s.get("reps")]
            if not loaded:
                continue
            # La meilleure série est celle qui donne le plus grand 1RM estimé : 60 kg x 8
            # (76 kg) bat 62,5 kg x 5 (72,9 kg), même si la charge est plus faible.
            best = max(loaded, key=lambda s: epley_1rm(s["weight_kg"], s["reps"]))
            points.append({
                "date": parse_time(workout["start_time"]).date().isoformat(),
                # Le titre tel qu'il apparaît dans la séance, donc dans ta langue.
                "exercice": exercise.get("title"),
                # :g supprime les décimales inutiles : 60.0 s'affiche « 60 », 62.5 reste « 62.5 ».
                "meilleure_serie": f"{best['weight_kg']:g} kg x {best['reps']}",
                "1rm_estime_kg": round(epley_1rm(best["weight_kg"], best["reps"]), 1),
                "series_de_travail": len(sets),
            })
    return points
```

### Exercice 4.2 : les deux tools

```python
async def _workouts_since(ctx: Context, weeks: int) -> tuple[datetime, list[dict]]:
    """Séances des N dernières semaines, en notifiant le client après chaque page lue.

    Ce n'est pas un tool (pas de décorateur @mcp.tool) : c'est une fonction interne,
    partagée par weekly_volume et exercise_progress. Le modèle ne la voit pas.
    """
    since = datetime.now(timezone.utc) - timedelta(weeks=weeks)

    async def on_page(page: int, page_count: int) -> None:
        # ctx.report_progress envoie une notification MCP « notifications/progress » :
        # un message JSON-RPC sans id, donc sans réponse attendue. Le client s'en sert
        # pour afficher une barre de progression ; le modèle, lui, ne la voit jamais.
        # Elle n'est envoyée que si le client a demandé à suivre la progression (il met
        # alors un progressToken dans sa requête) ; sinon l'appel ne fait rien.
        # La valeur `page` augmente à chaque appel, comme l'exige le protocole.
        await ctx.report_progress(page, total=page_count, message=f"Page {page}/{page_count} de séances lue")

    # get_workouts_since lit les pages de la plus récente à la plus ancienne et s'arrête
    # dès qu'il dépasse `since` ; il appelle on_page après chaque page.
    return since, await api().get_workouts_since(since, on_page=on_page)


@mcp.tool(annotations=READ_ONLY)
async def weekly_volume(
    # Injecté par le SDK, absent du schéma : le modèle ne voit que `weeks`.
    ctx: Context,
    weeks: Annotated[int, Field(ge=1, le=12, description="Nombre de semaines glissantes à analyser.")] = 4,
) -> dict[str, Any]:
    """Volume d'entraînement par groupe musculaire sur les N dernières semaines.
    Méthode pondérée : une série de travail compte 1 pour le muscle principal et
    0,5 pour chaque muscle secondaire ; échauffements exclus. Renvoie le total et
    la moyenne par semaine. Préférer ce tool à la lecture des séances une par une."""
    # La docstring ci-dessus est la description du tool : c'est elle qui aide le modèle
    # à choisir ce tool. La dernière phrase l'oriente explicitement vers le calcul côté
    # serveur plutôt que vers la lecture des séances une par une.
    since, workouts = await _workouts_since(ctx, weeks)
    totals = weighted_volume(workouts, await templates_by_id())
    # Tout le calcul est fait ici : le modèle reçoit une poignée de chiffres au lieu
    # de plusieurs semaines de séances brutes, ce qui économise son contexte.
    return {
        "periode": {"depuis": since.date().isoformat(), "semaines": weeks},
        "seances": len(workouts),
        "series_ponderees_total": totals,
        "series_ponderees_par_semaine": {m: round(v / weeks, 1) for m, v in totals.items()},
    }


@mcp.tool(annotations=READ_ONLY)
async def exercise_progress(
    ctx: Context,
    exercise: Annotated[str, Field(description="Nom ou partie du nom de l'exercice, ex. « Leg Press ».")],
    weeks: Annotated[int, Field(ge=1, le=26, description="Nombre de semaines à analyser.")] = 8,
) -> dict[str, Any]:
    """Évolution d'un exercice : meilleure série et 1RM estimé (Epley) à chaque
    séance, de la plus ancienne à la plus récente."""
    # On lit d'abord les séances de la période : on en a besoin pour la recherche par
    # nom (voir ci-dessous), puis pour calculer la progression.
    _, workouts = await _workouts_since(ctx, weeks)

    # Le catalogue Hevy est en anglais (« Bench Press (Barbell) »), alors que les séances
    # portent les noms dans la langue de l'utilisateur (« Développé Couché (Barre) »).
    # Le modèle passera le nom tel que l'utilisateur le dit : on cherche donc dans les
    # deux. Les deux dictionnaires associent un id de modèle d'exercice à un titre.
    catalog = {tid: t["title"] for tid, t in (await templates_by_id()).items()}
    local = {
        ex["exercise_template_id"]: ex["title"]
        for workout in workouts
        for ex in workout.get("exercises", [])
        if ex.get("exercise_template_id") and ex.get("title")
    }

    # Recherche insensible à la casse, sur une partie du nom. `catalog.keys() | local.keys()`
    # est l'union des ids des deux sources. Pour chaque id retenu, on garde de préférence
    # le nom vu dans les séances : c'est celui que l'utilisateur connaît.
    needle = exercise.lower()
    matches = {
        tid: local.get(tid) or catalog[tid]
        for tid in catalog.keys() | local.keys()
        if needle in catalog.get(tid, "").lower() or needle in local.get(tid, "").lower()
    }

    # Les deux erreurs ci-dessous s'adressent au modèle : le message lui dit quoi faire
    # ensuite. Comme OnusError hérite de ToolError, le client reçoit un résultat
    # is_error=True avec ce texte, et le modèle peut corriger sa demande puis rappeler
    # le tool. Avec un ValueError, il ne recevrait que « Error executing tool
    # exercise_progress », sans savoir pourquoi.
    if not matches:
        raise OnusError(
            f"Aucun exercice ne contient « {exercise} ». "
            "Consulte la resource onus://exercise-templates pour les noms exacts."
        )
    if len(matches) > 5:
        # Trop vague (ex. « press ») : on donne quelques exemples pour que le modèle
        # puisse choisir, ou te demander lequel tu voulais dire.
        examples = ", ".join(sorted(matches.values())[:10])
        raise OnusError(f"{len(matches)} exercices correspondent à « {exercise} », précise le nom. Exemples : {examples}")

    return {
        # Le modèle voit quels exercices ont été retenus : si la recherche a ratissé
        # trop large, il peut le remarquer et le signaler.
        "exercices_retenus": sorted(matches.values()),
        "points": progression(workouts, set(matches)),
    }
```

## Annexe B — Solution de l'exercice 7.5

```python
@mcp.tool(annotations=READ_ONLY)
async def volume_vs_targets(
    ctx: Context,
    targets: Annotated[ElicitationResult[VolumeTargets], Resolve(ask_targets)],
    weeks: Annotated[int, Field(ge=1, le=12, description="Nombre de semaines glissantes à analyser.")] = 4,
) -> dict[str, Any]:
    """Compare le volume pondéré par muscle aux cibles de l'utilisateur, qui lui sont
    demandées pendant l'appel. Renvoie, pour chaque muscle travaillé, les séries par
    semaine et un statut : sous la cible, dans la cible ou au-dessus."""
    if not isinstance(targets, AcceptedElicitation):  # refus ou annulation
        raise OnusError("L'utilisateur n'a pas donné ses cibles. Utilise weekly_volume sans comparaison.")
    t = targets.data
    if t.minimum > t.maximum:
        raise OnusError("Cibles incohérentes : le minimum dépasse le maximum. Redemande-les à l'utilisateur.")
    summary = await weekly_volume(ctx, weeks)

    def status(sets: float) -> str:
        if sets < t.minimum:
            return "sous la cible"
        if sets > t.maximum:
            return "au-dessus"
        return "dans la cible"

    return {
        "cibles": {"minimum": t.minimum, "maximum": t.maximum},
        "muscles": {
            muscle: {"series_par_semaine": sets, "statut": status(sets)}
            for muscle, sets in summary["series_ponderees_par_semaine"].items()
        },
    }
```

## Annexe C — server.py complet

Le fichier tel qu'il est à la fin de la journée, solutions comprises. L'ordre des blocs suit les étapes ; seuls les imports sont regroupés en haut.

```python
"""Serveur MCP Onus."""
import logging
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver import AcceptedElicitation, Context, Elicit, ElicitationResult, Resolve
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from analysis import progression, summarize_workout, weighted_volume
from api_client import ApiClient, OnusError

logger = logging.getLogger(__name__)

# --- Client API et cache (étapes 3 et 4) --------------------------------------

_client: ApiClient | None = None


def api() -> ApiClient:
    """Retourne le client API, créé au premier appel."""
    global _client
    if _client is None:
        api_key = os.environ.get("ONUS_API_KEY")
        base_url = os.environ.get("ONUS_API_URL")
        if not api_key or not base_url:
            raise OnusError("ONUS_API_KEY ou ONUS_API_URL absente de l'environnement du serveur.")
        _client = ApiClient(api_key, base_url)
    return _client


TEMPLATES_TTL_S = 24 * 3600
_templates: dict[str, dict] | None = None
_templates_loaded_at = 0.0


async def templates_by_id() -> dict[str, dict]:
    """Catalogue d'exercices indexé par id, rechargé toutes les 24 h."""
    global _templates, _templates_loaded_at
    if _templates is None or time.monotonic() - _templates_loaded_at > TEMPLATES_TTL_S:
        items = await api().get_all_exercise_templates()
        _templates = {t["id"]: t for t in items}
        _templates_loaded_at = time.monotonic()
        logger.info("Catalogue chargé : %d exercices", len(_templates))
    return _templates


@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncIterator[None]:
    global _client
    try:
        yield
    finally:
        if _client is not None:
            await _client.aclose()
            _client = None


mcp = MCPServer("onus", lifespan=lifespan, log_level="INFO")

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=True)


async def _workouts_since(ctx: Context, weeks: int) -> tuple[datetime, list[dict]]:
    """Séances des N dernières semaines, en notifiant le client après chaque page lue.

    Ce n'est pas un tool (pas de décorateur @mcp.tool) : c'est une fonction interne,
    partagée par weekly_volume et exercise_progress. Le modèle ne la voit pas.
    """
    since = datetime.now(timezone.utc) - timedelta(weeks=weeks)

    async def on_page(page: int, page_count: int) -> None:
        # ctx.report_progress envoie une notification MCP « notifications/progress » :
        # un message JSON-RPC sans id, donc sans réponse attendue. Le client s'en sert
        # pour afficher une barre de progression ; le modèle, lui, ne la voit jamais.
        # Elle n'est envoyée que si le client a demandé à suivre la progression (il met
        # alors un progressToken dans sa requête) ; sinon l'appel ne fait rien.
        # La valeur `page` augmente à chaque appel, comme l'exige le protocole.
        await ctx.report_progress(page, total=page_count, message=f"Page {page}/{page_count} de séances lue")

    # get_workouts_since lit les pages de la plus récente à la plus ancienne et s'arrête
    # dès qu'il dépasse `since` ; il appelle on_page après chaque page.
    return since, await api().get_workouts_since(since, on_page=on_page)


# --- Tools (étapes 3 et 4) ------------------------------------------------------

@mcp.tool(annotations=READ_ONLY)
async def list_recent_workouts(
    limit: Annotated[int, Field(ge=1, le=10, description="Nombre de séances à renvoyer, les plus récentes d'abord.")] = 5,
) -> list[dict]:
    """Liste les dernières séances d'entraînement sous forme compacte : date, titre,
    durée, exercices et nombre de séries de travail. Utiliser pour une vue d'ensemble ;
    pour le détail d'une séance, lire la resource onus://workout/{workout_id}."""
    data = await api().get_workouts(page=1, page_size=limit)
    return [summarize_workout(w) for w in data.get("workouts", [])]


@mcp.tool(annotations=READ_ONLY)
async def weekly_volume(
    # Injecté par le SDK, absent du schéma : le modèle ne voit que `weeks`.
    ctx: Context,
    weeks: Annotated[int, Field(ge=1, le=12, description="Nombre de semaines glissantes à analyser.")] = 4,
) -> dict[str, Any]:
    """Volume d'entraînement par groupe musculaire sur les N dernières semaines.
    Méthode pondérée : une série de travail compte 1 pour le muscle principal et
    0,5 pour chaque muscle secondaire ; échauffements exclus. Renvoie le total et
    la moyenne par semaine. Préférer ce tool à la lecture des séances une par une."""
    # La docstring ci-dessus est la description du tool : c'est elle qui aide le modèle
    # à choisir ce tool. La dernière phrase l'oriente explicitement vers le calcul côté
    # serveur plutôt que vers la lecture des séances une par une.
    since, workouts = await _workouts_since(ctx, weeks)
    totals = weighted_volume(workouts, await templates_by_id())
    # Tout le calcul est fait ici : le modèle reçoit une poignée de chiffres au lieu
    # de plusieurs semaines de séances brutes, ce qui économise son contexte.
    return {
        "periode": {"depuis": since.date().isoformat(), "semaines": weeks},
        "seances": len(workouts),
        "series_ponderees_total": totals,
        "series_ponderees_par_semaine": {m: round(v / weeks, 1) for m, v in totals.items()},
    }


@mcp.tool(annotations=READ_ONLY)
async def exercise_progress(
    ctx: Context,
    exercise: Annotated[str, Field(description="Nom ou partie du nom de l'exercice, ex. « Leg Press ».")],
    weeks: Annotated[int, Field(ge=1, le=26, description="Nombre de semaines à analyser.")] = 8,
) -> dict[str, Any]:
    """Évolution d'un exercice : meilleure série et 1RM estimé (Epley) à chaque
    séance, de la plus ancienne à la plus récente."""
    # On lit d'abord les séances de la période : on en a besoin pour la recherche par
    # nom (voir ci-dessous), puis pour calculer la progression.
    _, workouts = await _workouts_since(ctx, weeks)

    # Le catalogue Hevy est en anglais (« Bench Press (Barbell) »), alors que les séances
    # portent les noms dans la langue de l'utilisateur (« Développé Couché (Barre) »).
    # Le modèle passera le nom tel que l'utilisateur le dit : on cherche donc dans les
    # deux. Les deux dictionnaires associent un id de modèle d'exercice à un titre.
    catalog = {tid: t["title"] for tid, t in (await templates_by_id()).items()}
    local = {
        ex["exercise_template_id"]: ex["title"]
        for workout in workouts
        for ex in workout.get("exercises", [])
        if ex.get("exercise_template_id") and ex.get("title")
    }

    # Recherche insensible à la casse, sur une partie du nom. `catalog.keys() | local.keys()`
    # est l'union des ids des deux sources. Pour chaque id retenu, on garde de préférence
    # le nom vu dans les séances : c'est celui que l'utilisateur connaît.
    needle = exercise.lower()
    matches = {
        tid: local.get(tid) or catalog[tid]
        for tid in catalog.keys() | local.keys()
        if needle in catalog.get(tid, "").lower() or needle in local.get(tid, "").lower()
    }

    # Les deux erreurs ci-dessous s'adressent au modèle : le message lui dit quoi faire
    # ensuite. Comme OnusError hérite de ToolError, le client reçoit un résultat
    # is_error=True avec ce texte, et le modèle peut corriger sa demande puis rappeler
    # le tool. Avec un ValueError, il ne recevrait que « Error executing tool
    # exercise_progress », sans savoir pourquoi.
    if not matches:
        raise OnusError(
            f"Aucun exercice ne contient « {exercise} ». "
            "Consulte la resource onus://exercise-templates pour les noms exacts."
        )
    if len(matches) > 5:
        # Trop vague (ex. « press ») : on donne quelques exemples pour que le modèle
        # puisse choisir, ou te demander lequel tu voulais dire.
        examples = ", ".join(sorted(matches.values())[:10])
        raise OnusError(f"{len(matches)} exercices correspondent à « {exercise} », précise le nom. Exemples : {examples}")

    return {
        # Le modèle voit quels exercices ont été retenus : si la recherche a ratissé
        # trop large, il peut le remarquer et le signaler.
        "exercices_retenus": sorted(matches.values()),
        "points": progression(workouts, set(matches)),
    }


# --- Resources (étape 5) --------------------------------------------------------

@mcp.resource("onus://exercise-templates", mime_type="application/json")
async def exercise_templates() -> dict:
    """Catalogue des exercices (intégrés et personnalisés) avec leurs groupes
    musculaires. Sert à trouver un exercise_template_id."""
    templates = await templates_by_id()
    return {
        "exercices": [
            {
                "id": t["id"],
                "titre": t["title"],
                "principal": t.get("primary_muscle_group"),
                "secondaires": t.get("secondary_muscle_groups", []),
                "type": t.get("type"),
            }
            for t in templates.values()
        ]
    }


@mcp.resource("onus://workout/{workout_id}", mime_type="application/json")
async def workout_detail(workout_id: str) -> dict:
    """Détail complet d'une séance : exercices et séries."""
    return await api().get_workout(workout_id)


# --- Prompt (étape 6) -----------------------------------------------------------

@mcp.prompt(title="Bilan hebdomadaire")
def weekly_review(
    semaines: Annotated[str, Field(description="Nombre de semaines à analyser, ex. 1")] = "1",
    objectif: Annotated[str, Field(description="Objectif prioritaire, ex. hypertrophie")] = "hypertrophie",
) -> str:
    """Bilan d'entraînement guidé à partir des données de séances."""
    return f"""Fais le bilan de mes {semaines} dernière(s) semaine(s) d'entraînement. Objectif : {objectif}.

1. Appelle list_recent_workouts pour voir les séances.
2. Appelle weekly_volume avec weeks={semaines}.
3. Présente un tableau du volume pondéré par groupe musculaire, en séries par semaine.
4. Compare avec mes cibles de volume. Si tu ne les connais pas, demande-les-moi au lieu de les inventer.
5. Propose au plus trois ajustements concrets pour la semaine suivante."""


# --- Elicitation (étape 7.5) ----------------------------------------------------

class VolumeTargets(BaseModel):
    minimum: int = Field(ge=0, le=40, description="Séries par muscle et par semaine, au minimum")
    maximum: int = Field(ge=1, le=40, description="Séries par muscle et par semaine, au maximum")


async def ask_targets() -> Elicit[VolumeTargets]:
    # Toujours la même question : en mode 2026-07-28, le resolver est rejoué à chaque aller-retour.
    return Elicit("Quelles sont tes cibles de volume, en séries par muscle et par semaine ?", VolumeTargets)


@mcp.tool(annotations=READ_ONLY)
async def volume_vs_targets(
    ctx: Context,
    targets: Annotated[ElicitationResult[VolumeTargets], Resolve(ask_targets)],
    weeks: Annotated[int, Field(ge=1, le=12, description="Nombre de semaines glissantes à analyser.")] = 4,
) -> dict[str, Any]:
    """Compare le volume pondéré par muscle aux cibles de l'utilisateur, qui lui sont
    demandées pendant l'appel. Renvoie, pour chaque muscle travaillé, les séries par
    semaine et un statut : sous la cible, dans la cible ou au-dessus."""
    if not isinstance(targets, AcceptedElicitation):  # refus ou annulation
        raise OnusError("L'utilisateur n'a pas donné ses cibles. Utilise weekly_volume sans comparaison.")
    t = targets.data
    if t.minimum > t.maximum:
        raise OnusError("Cibles incohérentes : le minimum dépasse le maximum. Redemande-les à l'utilisateur.")
    summary = await weekly_volume(ctx, weeks)

    def status(sets: float) -> str:
        if sets < t.minimum:
            return "sous la cible"
        if sets > t.maximum:
            return "au-dessus"
        return "dans la cible"

    return {
        "cibles": {"minimum": t.minimum, "maximum": t.maximum},
        "muscles": {
            muscle: {"series_par_semaine": sets, "statut": status(sets)}
            for muscle, sets in summary["series_ponderees_par_semaine"].items()
        },
    }


# --- Lancement (étape 7.4) ------------------------------------------------------

if __name__ == "__main__":
    if os.environ.get("MCP_TRANSPORT") == "streamable-http":
        mcp.run(
            transport="streamable-http",
            port=int(os.environ.get("MCP_PORT", "8000")),
            stateless_http=True,
        )
    else:
        mcp.run()
```

## Annexe D — Réponses aux questions de compréhension

### Étape 2

1. **`OnusError` et ses deux parents.** En SDK v2, seules `ToolError` et `ResourceError` transmettent leur message au client. `OnusError` est levée depuis `api_client.py`, qui sert aux tools comme aux resources : elle hérite des deux pour que le message passe dans les deux cas. Avec un `RuntimeError`, le modèle ne recevrait que `Error executing tool list_recent_workouts`. Il ne saurait pas que la clé est refusée, et ne pourrait ni te le dire ni s'arrêter de réessayer.
2. **L'adresse en paramètre.** Pour deux raisons. Le nommage d'abord : l'adresse de Hevy reste dans `.env`, pas dans le code. Les tests ensuite : `conftest.py` passe une fausse adresse et un `MockTransport`, sans toucher au code du client.
3. **Les vraies réponses d'abord.** Les noms de champs viennent de sources tierces. Une fausse API écrite d'après ces sources donnerait des tests verts sur un code faux : le premier appel réel échouerait. `test_fake_api_uses_real_fields` empêche ce décalage de revenir.

### Étape 3

1. **Ce que lit le modèle.** Le nom du tool, sa description (la docstring), le schéma d'entrée (types, bornes, descriptions des `Field`) et la valeur retournée. Le client lit aussi les annotations (`read_only_hint`). Le modèle ne voit jamais le corps de la fonction, les commentaires ni les logs.
2. **Le rejet de `limit = 50`.** Le SDK valide les arguments contre le schéma généré par Pydantic avant d'appeler ta fonction. Le client reçoit un résultat `is_error`, et ton code n'est jamais exécuté : d'où aucune requête vers l'API.
3. **`print()` en stdio.** En stdio, stdout est le canal du protocole : le client y attend uniquement des messages JSON-RPC. Un `print()` y insère du texte que le client ne sait pas lire, ce qui provoque une erreur ou une déconnexion. `logging` écrit sur stderr, qui ne transporte pas le protocole.
4. **`Client` plutôt qu'un appel direct.** Un appel direct contourne tout ce que voit Claude : le schéma, la validation des arguments, la sérialisation en `structured_content`, la transmission des erreurs et les deux versions du protocole. Un tool qui lève un `ValueError` passerait un test direct, alors que le modèle ne verrait qu'un message vide.

### Étape 4

1. **Le calcul côté serveur.** Pour le contexte d'abord : douze séances détaillées représentent des milliers de tokens, le résumé quelques lignes. Pour la justesse ensuite : le calcul est déterministe et testé, alors que le modèle qui additionne des dizaines de séries pondérées peut se tromper. Enfin, un seul appel suffit au lieu d'une lecture par séance.
2. **Une `KeyError` dans `summarize_workout`.** Le modèle ne recevrait que `Error executing tool list_recent_workouts`, et la trace resterait dans les logs du serveur. Il ne faut pas pour autant tout convertir en `OnusError` : une `KeyError` est un bug du serveur, pas une erreur que le modèle peut corriger. `OnusError` est réservée aux cas où le message lui dit quoi faire. Les bugs de ce type se préviennent avec `test_fixtures.py`.
3. **Semaines glissantes.** `weeks=1` couvre les 7 derniers jours à partir de maintenant : un mercredi, cela va du mercredi précédent à aujourd'hui, et non du lundi à aujourd'hui. Si tu veux la semaine calendaire, ajoute un paramètre au tool ou précise-le dans sa description, sinon Claude présentera ce chiffre comme celui de « cette semaine ».
4. **La progression et le contexte.** Non. Les notifications de progression vont au client, qui peut les afficher à l'utilisateur ; seule la valeur retournée par le tool entre dans le contexte du modèle.

### Étapes 5 et 6

1. **Le catalogue en resource.** C'est une donnée de référence en lecture seule, sans paramètre ni calcul. Elle est contrôlée par l'application : dans Claude Code, c'est toi qui l'injectes avec `@onus:onus://exercise-templates`. En tool, le modèle pourrait la charger en entier de lui-même à chaque question, alors qu'`exercise_progress` en fait déjà la recherche côté serveur et renvoie vers elle seulement en cas d'échec.
2. **Erreur de tool contre erreur de resource.** Le résultat d'un tool est destiné au modèle : une erreur d'exécution reste un résultat (`is_error`), que le modèle lit pour corriger sa demande. Une resource est lue par l'application : une erreur est une erreur du protocole JSON-RPC, que le client traite comme une exception.
3. **Prompt contre tool.** Le prompt est déclenché par l'utilisateur (commande `/`) : il demande à Claude de te réclamer tes cibles dans la conversation, ce qui fonctionne avec n'importe quel client. Le tool est déclenché par le modèle, et le serveur demande les cibles par elicitation, ce qui exige un client qui la gère.

### Étape 7

1. **La même question.** En mode 2026-07-28, le serveur ne garde aucun état entre les allers-retours : l'appel est rejoué avec la réponse, et le resolver est exécuté de nouveau. Le SDK n'accepte la réponse que si la question rejouée est identique à celle qui a été posée. Avec l'heure dans le message, la question change à chaque passage : le SDK écarte la réponse (log « the question changed since it was asked ») et repose la question, indéfiniment. En mode legacy, la question n'est posée qu'une fois et le problème ne se voit pas : c'est pour ça que les tests tournent dans les deux modes.
2. **`targets` hors du schéma.** Un paramètre `Resolve(...)` est fourni par le SDK, pas par le modèle. S'il apparaissait dans le schéma, le modèle pourrait remplir les cibles lui-même et les inventer, exactement ce que l'elicitation doit empêcher.
3. **Stateless HTTP.** Le serveur ne garde rien par client : chaque requête porte tout ce qu'il faut, et MRTR rejoue les appels au lieu de les garder en suspens. Seul le cache du catalogue reste en mémoire. Il est commun à tous les clients et se reconstruit en un appel : deux instances derrière un load balancer ont chacune le leur, sans incohérence visible.
4. **Log contre progression.** Le `logger.debug` va sur stderr : seul celui qui lit les logs du serveur le voit (la console de l'Inspector, par exemple). La progression est un message du protocole, envoyé au client, qui peut l'afficher à l'utilisateur. Aucun des deux n'entre dans le contexte du modèle.

## Vérifications effectuées

Le code de ce tuto, solutions comprises, a été exécuté avec `mcp` 2.3.0, `httpx` 0.29 et Python 3.12 :

- les 36 tests passent : les 4 de `test_analysis.py` et les 16 de `test_server.py`, ces derniers dans les deux modes (legacy 2025-11-25 et 2026-07-28) ;
- les 5 tests de `test_fixtures.py` passent sur des fixtures de la forme attendue et sont ignorés quand elles sont absentes ;
- le `server.py` de l'Annexe C est celui qui a servi à ces tests ;
- un resolver dont la question change à chaque appel fait boucler l'elicitation en mode 2026-07-28 (réponse de l'Annexe D, étape 7) ;
- l'elicitation de `volume_vs_targets` ne pose la question qu'une fois dans les deux modes, et un refus renvoie un message exploitable ;
- le serveur démarre en Streamable HTTP stateless et répond à un client legacy comme à un client 2026-07-28.

## Points non vérifiés

Ces points sont à confirmer pendant la journée. Les points de contrôle de chaque étape sont prévus pour ça.

| Point | Source actuelle | Comment vérifier |
| --- | --- | --- |
| Noms de champs Hevy (pagination, séances, séries, modèles) | Sources tierces (MCP communautaires, apis.io) | Fixtures de l'étape 2 |
| Taille de page max des séances (10 supposé) et tri des séances | Hypothèse | Doc officielle Hevy, fixtures |
| Prise en charge du sampling par Claude Code | Absent de la doc Claude Code (l'elicitation, elle, est documentée) | Exercice facultatif de l'étape 7.6 |

## Sources

**Sources primaires (pages consultées) :**

- [Introduction to Model Context Protocol](https://anthropic.skilljar.com/introduction-to-model-context-protocol), Anthropic Academy : programme et objectifs.
- [Model Context Protocol: Advanced Topics](https://anthropic.skilljar.com/model-context-protocol-advanced-topics), Anthropic Academy : description des modules.
- [SDK Python MCP v2 — Nouveautés](https://py.sdk.modelcontextprotocol.io/whats-new/), [Tools](https://py.sdk.modelcontextprotocol.io/servers/tools/), [Resources](https://py.sdk.modelcontextprotocol.io/servers/resources/), [Prompts](https://py.sdk.modelcontextprotocol.io/servers/prompts/), [Lifespan](https://py.sdk.modelcontextprotocol.io/handlers/lifespan/), [Context](https://py.sdk.modelcontextprotocol.io/handlers/context/), [Progress](https://py.sdk.modelcontextprotocol.io/handlers/progress/), [Logging](https://py.sdk.modelcontextprotocol.io/handlers/logging/), [Elicitation](https://py.sdk.modelcontextprotocol.io/handlers/elicitation/), [Sampling and roots](https://py.sdk.modelcontextprotocol.io/handlers/sampling-and-roots/), [Running your server](https://py.sdk.modelcontextprotocol.io/run/).
- Code source du paquet `mcp` 2.3.0 installé : `mcp/server/mcpserver/exceptions.py` (`ToolError`, `ResourceError`), `resolve.py` (`Resolve`, `Elicit`, `Sample`), `client/client.py` (`Client`, modes), `cli/cli.py` (`mcp dev`).
- [Changelog de la spec MCP](https://modelcontextprotocol.io/specification/latest/changelog) et [annonce de la spec 2026-07-28](https://blog.modelcontextprotocol.io/posts/2026-07-28/).
- Documentation de Claude Code : [MCP](https://code.claude.com/docs/en/mcp) (`claude mcp add`, resources `@serveur:uri`, prompts `/mcp__serveur__prompt`, elicitation, tool search), [Permissions](https://code.claude.com/docs/en/permissions) (règles `deny` sur les tools MCP), [Référence CLI](https://code.claude.com/docs/en/cli-reference) (`--disallowedTools`), [Commandes](https://code.claude.com/docs/en/commands) (`/context`, `/permissions`).

**Sources tierces :**

- Pages DataCamp et Coursera des deux cours, pour le détail des modules.
- [apis.io — Hevy](https://apis.io/providers/hevy/) et documentation de MCP Hevy communautaires, pour les endpoints, l'en-tête `api-key` et les champs de données.

La documentation officielle de l'API Hevy ([developers.hevy.com](https://developers.hevy.com/docs)) n'a pas pu être lue : la page est rendue en JavaScript.
