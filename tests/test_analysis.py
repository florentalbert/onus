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
