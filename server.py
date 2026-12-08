"""Serveur MCP Onus.

Ce module déclare le serveur MCP et ses tools. Tout ce que le modèle « voit » d'un tool
vient d'ici : son nom (le nom de la fonction), sa description (la docstring), le schéma
de ses paramètres (les annotations de type et les `Field`) et la valeur qu'il renvoie.
Le corps des fonctions, les commentaires et les logs restent invisibles pour le modèle.
"""
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from analysis import summarize_workout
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


# --- Tools -----------------------------------------------------------------------------
#
# Pour chaque tool, le SDK génère un schéma JSON à partir de la signature :
# - Annotated[int, Field(ge=1, le=10, description=...)] devient un entier borné et décrit.
#   Le SDK valide les arguments contre ce schéma AVANT d'appeler la fonction : une valeur
#   hors bornes est rejetée sans que le code du tool s'exécute.
# - Le type de retour compte aussi : avec dict[str, Any] (ou list[dict]), le SDK publie
#   un schéma de sortie et renvoie le résultat dans `structured_content`, en plus du
#   texte JSON. Avec un `dict` nu, il n'y aurait que le texte.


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


# Lancé directement (python server.py), le serveur parle en stdio. Sous l'Inspector,
# `mcp run server.py` importe ce module et appelle mcp.run() lui-même.
if __name__ == "__main__":
    mcp.run()
