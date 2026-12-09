"""Calculs purs sur les données d'entraînement : aucun appel réseau, donc testables."""
from collections import defaultdict

from api_client import parse_time

WORKING_SET_TYPES = {"normal", "failure", "dropset"}
SYNERGIST_WEIGHT = 0.5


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


def target_status(sets: float, minimum: int, maximum: int) -> str:
    """Situe un volume hebdomadaire par rapport à une fourchette de séries."""
    if sets < minimum:
        return "sous la cible"
    if sets > maximum:
        return "au-dessus"
    return "dans la cible"
