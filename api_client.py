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
        logger.debug("%s %s %s", method, path, kwargs.get("params", ""))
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
