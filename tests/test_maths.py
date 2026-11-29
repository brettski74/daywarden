"""Reading and marking maths answers: ``policy.maths``, the command, and the sandbox routes."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from asgi import call
from policy import maths

ROOT = Path(__file__).resolve().parent.parent
FORM_PREFIX = "right value, wrong form: "


def verdict(form: str, expected: str, given: str) -> str:
    return str(maths.mark(form, expected, given))


def wrong_form(text: str) -> bool:
    return text.startswith(FORM_PREFIX)


@pytest.mark.parametrize(
    ("form", "expected", "given", "result"),
    [
        ("exact", "\\frac{1}{2}", "\\frac{1}{2}", "right"),
        ("exact", "\\frac{1}{2}", "0.5", "right"),
        ("exact", "\\frac{1}{2}", "\\frac12", "right"),
        ("exact", "\\frac{1}{2}", "0.49", "wrong"),
        ("exact", "2\\sqrt{3}", "2\\sqrt{3}", "right"),
        ("exact", "2\\sqrt{3}", "\\sqrt{3}\\cdot 2", "right"),
        ("exact", "2\\sqrt{3}", "2\\times\\sqrt3", "right"),
        ("exact", "2\\sqrt{3}", "3.46", "wrong"),
        ("decimal:2", "\\frac{1000}{49}", "20.41", "right"),
        ("decimal:2", "\\frac{1000}{49}", "20.42", "wrong"),
        ("decimal:2", "\\frac{1000}{49}", "-20.41", "wrong"),
        ("exponent", "x^7y^8", "y^8x^7", "right"),
        ("exponent", "2^7", "2^7", "right"),
        ("exponent", "6a^5b^2", "6a^{5}b^{2}", "right"),
        ("exact", "x=6, x=-16", "x=-16, x=6", "right"),
        ("exact", "x=6, x=-16", "x=-16", "wrong"),
        ("exact", "x=6, x=-16", "x=6, x=-15", "wrong"),
        ("exact", "-\\frac{a}{2}", "\\frac{-a}{2}", "right"),
        ("exact", "x\\ge -1", "-1\\le x", "right"),
        ("exact", "x\\ge -1", "x\\le -1", "wrong"),
        ("exact", "x\\ge -1", "x>-1", "wrong"),
        ("exact", "x=3", "x=4", "wrong"),
        ("exact", "[-1,\\infty)", "[-1, \\infty)", "right"),
        ("exact", "[-1,\\infty)", "(-1,\\infty)", "wrong"),
        ("exact", "(-\\infty,2]", "\\left(-\\infty,2\\right]", "right"),
        ("exact", "x=\\pm 4", "x=4, x=-4", "right"),
        ("exact", "5", "x", "wrong"),
        ("exact", "x=5", "5", "wrong"),
    ],
)
def test_marking_by_value(form, expected, given, result):
    assert verdict(form, expected, given) == result


@pytest.mark.parametrize(
    ("form", "expected", "given", "hint"),
    [
        ("exact", "\\frac{1}{2}", "\\frac{2}{4}", "lowest terms"),
        ("fraction", "\\frac{1}{2}", "0.5", "fraction"),
        ("exact", "2\\sqrt{3}", "\\sqrt{12}", "simplify the root"),
        ("exact", "2\\sqrt{3}", "\\frac{6}{\\sqrt{3}}", "denominator"),
        ("exact", "9", "\\frac{18}{2}", "whole number"),
        ("exact", "9", "3^2", "power"),
        ("exact", "5", "2+3", "sum"),
        ("exact", "6", "2\\cdot 3", "multiply"),
        ("exact", "2\\sqrt{3}", "\\sqrt{3}+\\sqrt{3}", "like terms"),
        ("exact", "\\sqrt{6}", "\\sqrt{2}\\sqrt{3}", "roots"),
        ("exact", "2", "4\\div 2", "fraction"),
        ("exact", "-\\frac{1}{2}", "\\frac{1}{-2}", "minus sign"),
        ("exact", "-\\frac{a}{2}", "\\frac{-2a}{4}", "lowest terms"),
        ("exact", "2x", "x+x", "like terms"),
        ("decimal:2", "\\frac{1000}{49}", "20.4", "2 decimal places"),
        ("decimal:2", "\\frac{1000}{49}", "20.408", "2 decimal places"),
        ("decimal:2", "\\frac{1000}{49}", "\\frac{1000}{49}", "decimal"),
        ("exponent", "2^7", "128", "power"),
        ("exponent", "6a^5b^2", "3\\cdot 2a^5b^2", "coefficient"),
        ("exponent", "x^7", "x^3x^4", "combine"),
        ("exponent", "x^7", "x^{3+4}", "sum"),
        ("exact", "x=6", "2x=12", "letter"),
        ("exact", "[-1,\\infty)", "[-\\frac{2}{2}, \\infty)", "whole number"),
    ],
)
def test_marking_a_right_value_in_the_wrong_form(form, expected, given, hint):
    result = verdict(form, expected, given)
    assert wrong_form(result), result
    assert hint in result


def test_a_decimal_must_be_within_half_a_unit_of_its_last_place():
    # 20.408163... rounds to 20.41 at two places, 20.4 at one, and 20 at none.
    assert verdict("decimal:1", "\\frac{1000}{49}", "20.4") == "right"
    assert verdict("decimal:1", "\\frac{1000}{49}", "20.5") == "wrong"
    assert verdict("decimal:0", "\\frac{1000}{49}", "20") == "right"
    assert verdict("decimal:3", "\\sqrt{2}", "1.414") == "right"
    assert verdict("decimal:3", "\\sqrt{2}", "1.415") == "wrong"


@pytest.mark.parametrize(
    "text",
    ["\\frac{1}{", "\\frac{1}{2", "1+", "(1+2", "[1,2}", "\\sqrt[4]{2}", "\\text{cm}", "x==2", "x<y<z", "1/0", "\\frac{1}{0}",
     "\\sqrt{-4}", "9^{9^{9}}", "x^2^3", "$", "\\foo", "", "  ", "1,", ",1", "2^", "\\placeholder{}"],
)
def test_an_answer_that_cannot_be_read_is_refused(text):
    with pytest.raises(maths.MathError):
        maths.mark("exact", "1", text)


def test_an_expected_answer_that_cannot_be_read_is_named_as_such():
    with pytest.raises(maths.MathError, match="expected answer"):
        maths.mark("exact", "\\frac{1}{", "1")
    with pytest.raises(maths.MathError, match="answer form"):
        maths.mark("round", "1", "1")


def test_input_is_never_evaluated_as_code():
    for text in ["__import__('os').system('true')", "\\frac{__import__('os')}{2}", "x.__class__"]:
        with pytest.raises(maths.MathError):
            maths.mark("exact", "1", text)
    assert len(maths.MAX_LENGTH * "1") <= maths.MAX_LENGTH
    with pytest.raises(maths.MathError, match="too long"):
        maths.mark("exact", "1", "1" * (maths.MAX_LENGTH + 1))
    with pytest.raises(maths.MathError, match="deeply"):
        maths.mark("exact", "1", "(" * 100 + "1" + ")" * 100)


def test_mathlive_shapes_are_read():
    # What the field itself writes: unbraced single digits, \left and \right, spaces, subscripts.
    assert verdict("exact", "\\frac{3}{4}", "\\frac34") == "right"
    assert verdict("exact", "\\sqrt{3}", "\\sqrt3") == "right"
    assert verdict("exact", "x_1=2", "x_{1}=2") == "right"
    assert verdict("exact", "\\frac{x+1}{2}", "\\frac{x+1}{2}") == "right"
    assert verdict("exact", "\\sqrt[3]{2}", "\\sqrt[3]{2}") == "right"
    assert verdict("exact", "2\\pi", "\\pi\\cdot2") == "right"
    assert verdict("exact", "-\\frac{1}{2}", "−\\frac{1}{2}") == "right"
    assert verdict("exact", "x\\le 2", "x≤2") == "right"
    assert verdict("exact", "x", "\\left(x\\right)") == "right"


def test_the_answer_is_read_back_for_the_sandbox():
    assert maths.read_back("\\frac{1}{2}") == "frac(1 / 2)"
    assert maths.read_back("x=6, x=-16").splitlines() == ["x = 6", "x = -16"]


def run_command(*args: str):
    return subprocess.run(
        [sys.executable, "-m", "policy.maths", *args], cwd=ROOT, capture_output=True, text=True
    )


def test_the_command_prints_one_verdict():
    run = run_command("mark", "--form", "exact", "--expected", "\\frac{1}{2}", "\\frac{2}{4}")
    assert run.returncode == 0
    assert run.stdout.strip() == "right value, wrong form: write the fraction in lowest terms"
    run = run_command("mark", "--form", "exact", "--expected", "\\frac{1}{2}", "0.49")
    assert run.stdout.strip() == "wrong"


def test_the_command_takes_values_and_answers_that_start_with_a_minus_sign():
    run = run_command("mark", "--form", "exact", "--expected", "-\\frac{a}{2}", "\\frac{-a}{2}")
    assert run.stdout.strip() == "right", run.stderr
    run = run_command("mark", "--form", "exact", "--expected", "-16", "-16")
    assert run.stdout.strip() == "right", run.stderr
    run = run_command("mark", "--form", "exact", "--expected", "\\frac{1}{2}", "-\\frac{1}{2}")
    assert run.stdout.strip() == "wrong"
    run = run_command("mark", "--expected", "-1", "--form", "exact", "-1")
    assert run.stdout.strip() == "right", run.stderr


def test_the_command_prints_the_problem_and_exits_non_zero_for_an_unreadable_answer():
    run = run_command("mark", "--form", "exact", "--expected", "\\frac{1}{", "1")
    assert run.returncode != 0
    assert "cannot be read" in run.stderr
    assert run.stdout == ""
    run = run_command("mark", "--form", "exact", "--expected", "1", "\\frac{1}{")
    assert run.returncode != 0


# --- the sandbox routes --------------------------------------------------------------------

@pytest.fixture
def service(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from policy.app import create_app

    monkeypatch.setenv("POLICY_FILE", str(tmp_path / "missing.yaml"))
    monkeypatch.setenv("POLICY_DB", str(tmp_path / "policy.sqlite3"))
    monkeypatch.setenv("DECISION_LOG", str(tmp_path / "decisions.jsonl"))
    return create_app()


def test_the_service_serves_the_sandbox_and_its_bundled_assets(service):
    status, body, headers = call(service, "GET", "/maths/sandbox", scheme="http")
    assert status == 200
    assert "<math-field" in body
    assert "https://" not in body.replace("http://www.w3.org", "")
    for name, kind in (("mathlive.min.js", "javascript"), ("mathlive-static.css", "css"), ("maths_field.js", "javascript"), ("fonts/KaTeX_Main-Regular.woff2", "woff2")):
        status, _, headers = call(service, "GET", f"/maths/assets/{name}", scheme="http")
        assert status == 200 and kind in headers["content-type"][0]


def test_the_asset_route_serves_nothing_outside_the_maths_folder(service):
    for path in ("/maths/assets/../favicon.png", "/maths/assets/..%2Ffavicon.png", "/maths/assets/nothing.js", "/maths/assets/fonts"):
        status, _, _ = call(service, "GET", path, scheme="http")
        assert status == 404


def test_the_sandbox_marks_an_answer_through_the_service(service):
    def mark(**body):
        status, text, _ = call(service, "POST", "/maths/sandbox/mark", json_body=body, scheme="http")
        return status, json.loads(text)

    status, reply = mark(expected="2\\sqrt{3}", form="exact", answer="\\sqrt{12}")
    assert status == 200
    assert reply["kind"] == "form" and reply["verdict"].startswith(FORM_PREFIX)
    assert reply["read"] == "root2(12)"
    assert mark(expected="2\\sqrt{3}", form="exact", answer="2\\sqrt{3}")[1]["verdict"] == "right"
    assert "cannot be read" in mark(expected="1", form="exact", answer="\\frac{1}{")[1]["error"]
    assert "expected answer" in mark(expected="\\frac{", form="exact", answer="1")[1]["error"]
    assert mark(expected="1", form="exact", answer="")[1]["verdict"] == ""
    assert mark(expected="1", form="exact")[0] == 400
    assert mark(expected="1", form="exact", answer="1" * 5000)[0] == 413
