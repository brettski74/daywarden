"""S050.7: the sample word problem pool, and the sample policy's commented maths tasks for the older child."""

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from policy import sentence_pools, word_problems  # noqa: E402
from policy.hierarchy import load  # noqa: E402

SAMPLE = ROOT / "config" / "word_problem_pools" / "grade-9-sample.yaml"
MARK = "# The older child's Grade 9 maths tasks"


def test_the_sample_pool_has_the_five_problems_and_each_passes_the_load_checks():
    pool = sentence_pools.load_pool(SAMPLE, "problems")
    texts = [problem["text"] for problem in pool.sentences]
    assert len(texts) == 5
    assert any("Eason has 16 coins" in text for text in texts)
    assert any("sphere has a radius of 10 cm" in text for text in texts)
    assert "The sum of three consecutive even integers is 138. Determine the integers." in texts
    assert any(text.startswith("Savannah is currently 4 times as old as Harris. In six years") for text in texts)
    kinds = [word_problems._pool_problem(problem, pool.difficulty, None, f"problem {number}").stored["kind"] for number, problem in enumerate(pool.sentences, 1)]
    assert kinds.count("word") == 3 and kinds.count("formula") == 2


def test_the_commented_maths_tasks_load_once_the_older_child_is_enrolled(tmp_path):
    """Follow the sample policy's own comment: uncomment the group and the tasks, and the policy loads with all four."""
    text = (ROOT / "config" / "policy.yaml").read_text(encoding="utf-8")
    assert MARK in text
    start = text.index("#   older:\n")
    group = re.match(r"(?:#[^\n]*\n){2}", text[start:]).group(0)
    text = text.replace(group, re.sub(r"(?m)^# ?", "", group), 1)
    block_start = text.index("# tasks:\n")
    block = re.match(r"(?:#[^\n]*\n)+", text[block_start:]).group(0)
    tasks = re.sub(r"(?m)^# ?", "", block)
    text = text.replace(block, "", 1)
    config = tmp_path / "config"
    shutil.copytree(ROOT / "config", config, ignore=shutil.ignore_patterns(".git"))
    (config / "policy.yaml").write_text(text.replace("older-child.lan", "192.0.2.77"), encoding="utf-8")
    (config / "tasks.d" / "maths.yaml").write_text(tasks, encoding="utf-8")
    policy = load(config / "policy.yaml")
    older = {task.key.type: task.key.name for task in policy.tasks if "older" in task.groups}
    assert older == {"equations": "Equations", "exponents": "Exponents", "inequalities": "Inequalities", "word_problems": "Word problems"}
