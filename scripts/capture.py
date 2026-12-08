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
