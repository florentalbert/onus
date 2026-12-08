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
