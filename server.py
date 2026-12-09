"""Serveur MCP Onus.

Ce module déclare le serveur MCP et ses tools. Tout ce que le modèle « voit » d'un tool
vient d'ici : son nom (le nom de la fonction), sa description (la docstring), le schéma
de ses paramètres (les annotations de type et les `Field`) et la valeur qu'il renvoie.
Le corps des fonctions, les commentaires et les logs restent invisibles pour le modèle.
"""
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

from analysis import progression, summarize_workout, target_status, weighted_volume
from api_client import ApiClient, OnusError

# Les logs partent sur stderr. En transport stdio, c'est essentiel : stdout est réservé
# aux messages JSON-RPC du protocole, et un simple print() y casserait la communication.
logger = logging.getLogger(__name__)

# --- Client HTTP partagé --------------------------------------------------------------

# Un seul client HTTP pour toute la vie du serveur : il garde ses connexions ouvertes
# d'un appel de tool à l'autre. Les tests le remplacent par un client branché sur une
# fausse API (voir tests/conftest.py, qui fait monkeypatch.setattr(server, "_client", ...)).
_client: ApiClient | None = None


def api() -> ApiClient:
    """Retourne le client API, créé au premier appel."""
    global _client
    if _client is None:
        api_key = os.environ.get("ONUS_API_KEY")
        base_url = os.environ.get("ONUS_API_URL")
        if not api_key or not base_url:
            # OnusError hérite de ToolError et de ResourceError : son message est
            # transmis tel quel au modèle, qui peut alors te dire quoi corriger.
            # Une autre exception ne lui laisserait que « Error executing tool <nom> ».
            raise OnusError("ONUS_API_KEY ou ONUS_API_URL absente de l'environnement du serveur.")
        _client = ApiClient(api_key, base_url)
    return _client


# --- Cache du catalogue d'exercices ----------------------------------------------------

# Le catalogue (plusieurs centaines de modèles d'exercices, sur plusieurs pages d'API)
# change rarement. On le charge une fois, puis on le garde 24 h en mémoire, pour ne pas
# refaire 5 requêtes à chaque appel de weekly_volume ou exercise_progress.
TEMPLATES_TTL_S = 24 * 3600
_templates: dict[str, dict] | None = None
_templates_loaded_at = 0.0


async def templates_by_id() -> dict[str, dict]:
    """Catalogue d'exercices indexé par id, rechargé toutes les 24 h."""
    global _templates, _templates_loaded_at
    # time.monotonic() plutôt que time.time() : il ne recule jamais, même si l'horloge
    # système change (passage à l'heure d'hiver, synchronisation NTP...).
    if _templates is None or time.monotonic() - _templates_loaded_at > TEMPLATES_TTL_S:
        items = await api().get_all_exercise_templates()
        _templates = {t["id"]: t for t in items}
        _templates_loaded_at = time.monotonic()
        logger.info("Catalogue chargé : %d exercices", len(_templates))
    return _templates


# --- Serveur MCP -----------------------------------------------------------------------


@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncIterator[None]:
    """Cycle de vie du serveur : le code après `yield` s'exécute à l'arrêt.

    On en profite pour fermer proprement le client HTTP, s'il a été créé.
    """
    global _client
    try:
        yield
    finally:
        if _client is not None:
            await _client.aclose()
            _client = None


# Le nom "onus" est celui que verra le client MCP (dans Claude Code, les tools
# s'appelleront mcp__onus__<nom_du_tool>).
mcp = MCPServer("onus", lifespan=lifespan, log_level="INFO")

# Les annotations sont des indices pour le client, pas pour le modèle :
# - read_only_hint=True : le tool ne modifie rien, le client peut l'appeler sans
#   demander de confirmation à l'utilisateur ;
# - open_world_hint=True : le tool parle à un système extérieur (l'API Hevy), ses
#   résultats peuvent donc changer d'un appel à l'autre.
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


# --- Tools -----------------------------------------------------------------------------
#
# Pour chaque tool, le SDK génère un schéma JSON à partir de la signature :
# - Annotated[int, Field(ge=1, le=10, description=...)] devient un entier borné et décrit.
#   Le SDK valide les arguments contre ce schéma AVANT d'appeler la fonction : une valeur
#   hors bornes est rejetée sans que le code du tool s'exécute.
# - Le type de retour compte aussi : avec dict[str, Any] (ou list[dict]), le SDK publie
#   un schéma de sortie et renvoie le résultat dans `structured_content`, en plus du
#   texte JSON. Avec un `dict` nu, il n'y aurait que le texte.
# - Un paramètre de type Context n'apparaît pas dans le schéma : le SDK l'injecte.


@mcp.tool(annotations=READ_ONLY)
async def list_recent_workouts(
    limit: Annotated[int, Field(ge=1, le=10, description="Nombre de séances à renvoyer, les plus récentes d'abord.")] = 5,
) -> list[dict]:
    """Liste les dernières séances d'entraînement sous forme compacte : date, titre,
    durée, exercices et nombre de séries de travail. Utiliser pour une vue d'ensemble ;
    pour le détail d'une séance, lire la resource onus://workout/{workout_id}."""
    data = await api().get_workouts(page=1, page_size=limit)
    # summarize_workout réduit chaque séance à quelques champs : c'est ce résumé, et
    # non la séance complète, qui entre dans le contexte du modèle.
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

# --- Étape 7.5 : elicitation ----------------------------------------------------------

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
    # Quand ce corps s'exécute, le SDK a déjà posé la question (resolver ask_targets) et
    # injecté la réponse dans `targets`. `targets` n'est pas dans le schéma du tool : le
    # modèle ne peut pas inventer les cibles, seul l'utilisateur les fournit.
    #
    # Avec ElicitationResult[...], les trois issues arrivent ici : AcceptedElicitation
    # (avec .data), DeclinedElicitation et CancelledElicitation. Les deux dernières ne
    # sont pas des erreurs de protocole : on les transforme en OnusError, dont le message
    # revient au modèle (is_error) pour qu'il se rabatte sur weekly_volume.
    if not isinstance(targets, AcceptedElicitation):
        raise OnusError("L'utilisateur n'a pas donné ses cibles. Utilise weekly_volume sans comparaison.")
    t = targets.data  # déjà validé par Pydantic contre VolumeTargets (bornes ge/le)
    # Une contrainte entre deux champs ne s'exprime pas dans le schéma d'un formulaire
    # d'elicitation (champs simples uniquement) : on la vérifie ici.
    if t.minimum > t.maximum:
        raise OnusError("Cibles incohérentes : le minimum dépasse le maximum. Redemande-les à l'utilisateur.")

    # Un tool décoré reste une fonction Python : on réutilise weekly_volume avec le même
    # ctx, ce qui garde ses notifications de progression.
    summary = await weekly_volume(ctx, weeks)
    return {
        "cibles": {"minimum": t.minimum, "maximum": t.maximum},
        "muscles": {
            muscle: {"series_par_semaine": sets, "statut": target_status(sets, t.minimum, t.maximum)}
            for muscle, sets in summary["series_ponderees_par_semaine"].items()
        },
    }



# Lancé directement (python server.py), le serveur parle en stdio. Sous l'Inspector,
# `mcp run server.py` importe ce module et appelle mcp.run() lui-même.
if __name__ == "__main__":
    if os.environ.get("MCP_TRANSPORT") == "streamable-http":
        mcp.run(
            transport="streamable-http",
            port=int(os.environ.get("MCP_PORT", "8000")),
            stateless_http=True,
        )
    else:
        mcp.run()

