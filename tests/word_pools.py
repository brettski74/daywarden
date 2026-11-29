"""Word problem pools and a policy for the tests of S050.5: the story's example pool, and a helper to load one."""

import copy
import json
from pathlib import Path

import yaml

from conftest import merge_task_types

YOUNGER = "192.0.2.40"
POOL = "Grade 9 word problems"
COINS = {
    "text": (
        "Eason has 16 coins made up of quarters and dimes. Zoe has twice as many dimes and 1/3 as many quarters. "
        "If they both have the same amount of money, how many coins does Zoe have?"
    ),
    "variables": {"d": 10},
    "equations": [r"10d + 25(16 - d) = 20d + 25\cdot\frac{16 - d}{3}"],
    "quantities": [
        {"name": "Eason's dimes", "value": "d"},
        {"name": "Eason's quarters", "value": "16 - d"},
        {"name": "Zoe's dimes", "value": "2d"},
        {"name": "Zoe's quarters", "value": r"\frac{16 - d}{3}"},
        {"name": "Zoe's coins", "value": r"2d + \frac{16 - d}{3}", "unit": "coins", "asked": True},
        {"name": "Eason's money", "value": "10d + 25(16 - d)", "unit": "cents"},
    ],
    "steps": [
        {"note": "Let d be Eason's dimes. His quarters are 16 - d.", "maths": "16 - d = 6"},
        {"note": "Same money", "maths": r"10d + 25(16 - d) = 20d + 25\cdot\frac{16 - d}{3}"},
        {"note": "Multiply by 3 and collect terms", "maths": "800 = 80d"},
        {"note": "Zoe's coins", "maths": r"2(10) + \frac{16 - 10}{3} = 22"},
    ],
}
SPHERE = {
    "text": (
        "A sphere has a radius of 10 cm and a cone has a radius of 14 cm. Their volumes are equal. "
        "Isolate for the cone's height, then find it in cm to 2 decimal places."
    ),
    "level_of_difficulty": 2,
    "equation": r"\frac{4}{3}\pi r_s^3 = \frac{1}{3}\pi r_c^2 h",
    "formulas": [r"V_s = \frac{4}{3}\pi r_s^3", r"V_c = \frac{1}{3}\pi r_c^2 h"],
    "known": {"r_s": 10, "r_c": 14},
    "isolate": "h",
    "isolated": r"h = \frac{4r_s^3}{r_c^2}",
    "answer": {"value": "h", "places": 2, "unit": "cm"},
    "steps": [
        {"note": "Set the volumes equal", "maths": r"\frac{4}{3}\pi r_s^3 = \frac{1}{3}\pi r_c^2 h"},
        {"note": "Multiply by 3, divide by pi r_c squared", "maths": r"h = \frac{4r_s^3}{r_c^2}"},
        {"note": "Substitute", "maths": r"h = \frac{4(1000)}{196} = \frac{1000}{49}"},
        {"note": "Round to 2 decimal places: h is about 20.41 cm"},
    ],
}
EXAMPLE = {"name": POOL, "level_of_difficulty": 3, "problems": [COINS, SPHERE]}


def pool(*problems: dict, name: str = POOL, level: float = 3) -> dict:
    return {"name": name, "level_of_difficulty": level, "problems": [copy.deepcopy(item) for item in problems]}


def write_pool(directory: Path, data: dict, file: str = "word.yaml") -> Path:
    folder = directory / "word_problem_pools"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / file
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def house(body: dict, name: str = "Word problems") -> str:
    tasks = f"  word_problems:\n    {name}:\n      group: younger\n      body: {json.dumps(body)}\n"
    return f"""\
entry: gate
timezone: America/Toronto
hostname: tasks.example
port: 443
client_groups:
  younger:
    addresses: ["{YOUNGER}"]
tasks:
{merge_task_types(tasks)}rule_sets:
  gate:
    - condition: always
      when_true: {{ action: allow }}
"""
