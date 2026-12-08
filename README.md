# Onus

Onus is a read-only [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server, written in Python, that gives an AI assistant such as Claude access to your strength-training history from a workout-tracking API.

Rather than handing raw workouts to the model, Onus does the maths server-side: weighted volume per muscle group, estimated one-rep max, progression over time. The model only receives compact summaries, which keeps its context small and its answers grounded in exact numbers.

Onus never writes to your account.

## Why this repository exists

This is a learning project, not a product. It exists only to explore how MCP works today: the current Python SDK (v2), the `2026-07-28` version of the protocol alongside the legacy one, and the primitives a server can expose (tools, resources, prompts, progress notifications, elicitation, stdio and Streamable HTTP transports).

The workout data is just a realistic playground for those concepts. The code favours clarity over completeness, and is heavily commented to explain the MCP mechanics. Expect no support, no releases and no stability guarantees.

## Status

This repository is built step by step by following the tutorial in [`docs/`](docs/) (in French). Steps 1 to 4 are done.

| Primitive | Name | Purpose | Status |
| --- | --- | --- | --- |
| Tool | `list_recent_workouts` | Compact list of your latest workouts | ✅ |
| Tool | `weekly_volume` | Weighted sets per muscle group over the last N weeks | ✅ |
| Tool | `exercise_progress` | Best set and estimated 1RM per session for one exercise | ✅ |
| Tool | `volume_vs_targets` | Compares volume to targets asked during the call (elicitation) | Planned |
| Resource | `onus://exercise-templates` | Exercise catalogue (cached) | Planned |
| Resource template | `onus://workout/{workout_id}` | Full detail of one workout | Planned |
| Prompt | `weekly_review` | Guided weekly review | Planned |

### Calculation rules

- A working set (`normal`, `failure`, `dropset`) counts **1** for the exercise's primary muscle and **0.5** for each secondary muscle. Warm-up sets are ignored.
- The estimated 1RM uses the Epley formula: `weight × (1 + reps / 30)`.
- `exercise_progress` matches exercise names both in the (English) exercise catalogue and in your workouts, whose names may be localised (e.g. "Développé Couché (Barre)").

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- An API key for the workout-tracking service
- Node.js (`npx`), only to use the MCP Inspector

## Setup

```bash
uv sync
```

Create a `.env` file at the root of the repository (it is git-ignored):

```dotenv
ONUS_API_KEY=your-api-key
ONUS_API_URL=https://api.example.com
```

The code never hard-codes the API address: it only lives in `.env`.

## Usage

### With the MCP Inspector

The Inspector does not forward its own environment to the server it starts, so pass the variables explicitly:

```bash
set -a; source .env; set +a
npx @modelcontextprotocol/inspector \
  -e ONUS_API_KEY="$ONUS_API_KEY" -e ONUS_API_URL="$ONUS_API_URL" \
  uv run mcp run server.py
```

### With Claude Code

```bash
claude mcp add --transport stdio --scope user onus \
  -- uv run --directory /absolute/path/to/onus --env-file /absolute/path/to/onus/.env python server.py
```

Then type `/mcp` in Claude Code to check the connection and list the tools.

## Tests

```bash
uv run pytest -q
```

- `tests/test_server.py` talks to the server through a real MCP client, backed by a fake API (`httpx.MockTransport`). Each test runs twice: with a legacy client (protocol `2025-11-25`) and with a `2026-07-28` client.
- `tests/test_analysis.py` covers the pure calculations with hand-written data.
- `tests/test_fixtures.py` checks that real API responses have the shape the code expects. It is skipped unless you capture them first:

  ```bash
  PYTHONPATH=. uv run --env-file .env python scripts/capture.py
  ```

  Captured responses go to `tests/fixtures/`, which is git-ignored because it contains personal data.

## Project layout

```
server.py          MCP server: tools, annotations, progress notifications
analysis.py        Pure calculations: summaries, weighted volume, Epley 1RM, progression
api_client.py      Async HTTP client: auth header, pagination, errors readable by the model
scripts/capture.py Saves real API responses as test fixtures
tests/             MCP end-to-end tests, calculation tests, fixture checks
docs/              Step-by-step tutorial (French)
```

The modules sit at the repository root, not in `src/`, so that `mcp run server.py` can import them without packaging.

## Error handling

Errors meant for the model are raised as `OnusError`, which inherits from both `ToolError` and `ResourceError`: the MCP SDK forwards their message to the client, so the model can tell you what to fix (missing key, unknown exercise…). Any other exception reaches the model only as a generic `Error executing tool <name>`.
