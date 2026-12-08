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
