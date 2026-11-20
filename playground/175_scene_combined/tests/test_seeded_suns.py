"""Idea 175: the fixed suns of the seeds are idea 169's seeded values. The rule (python random.Random(seed): az = uniform(0, 360)
then el = uniform(30, 70)) is recomputed here, in a test only; the flow reads the values and compares them with idea
169's config. No GPU."""
import json

import conftest  # noqa: F401
from conftest import IDEA, REPO

import run_flow as R

import random


def _seeded_sun(seed):
    r = random.Random(int(seed))
    az = r.uniform(0.0, 360.0)
    el = r.uniform(30.0, 70.0)
    return f"{az:.4f},{el:.4f}"


def test_the_recomputed_suns_equal_the_config_values():
    for seed, want in R.CFG["sun_seed_dirs"].items():
        assert _seeded_sun(int(seed)) == want


def test_the_config_suns_equal_idea_169s_config():
    c169 = json.loads((REPO / "winning_ideas" / "169_scene_shadow_tables" / "configs" / "scene_shadow_tables.json")
                      .read_text(encoding="utf-8"))
    assert c169["sun_seed_dirs"] == R.CFG["sun_seed_dirs"]
    assert R.SUN_169 == R.CFG["sun_seed_dirs"]


def test_the_suns_stay_in_the_plan_range():
    for seed in R.CFG["seeds"]:
        az, el = (float(x) for x in R.CFG["sun_seed_dirs"][str(seed)].split(","))
        assert 0.0 <= az < 360.0 and 30.0 <= el < 70.0


def test_the_seed_1337_sun_is_the_one_of_the_checks():
    assert R.CFG["sun_seed_dirs"]["1337"] == "222.3910,51.3306"
    assert R.CFG["check"]["seed"] == 1337
