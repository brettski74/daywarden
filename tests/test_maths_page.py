"""The maths sandbox page: a MathLive field with a template toolbar, run in a headless browser."""

import json
import time

import pytest

from maths_browser import browser_page, chromium, maths_server  # noqa: F401  (fixtures)


def answer(page) -> str:
    return page.eval_on_selector("#answer", "field => field.value")


def settle(page, text: str, selector: str = "#verdict", exact: bool = False) -> None:
    """Wait for the debounced check to land with the expected text."""
    page.wait_for_function(
        "([selector, text, exact]) => { const got = document.querySelector(selector).textContent; return exact ? got === text : got.includes(text); }",
        arg=[selector, text, exact],
        timeout=5000,
    )


def test_each_toolbar_button_inserts_its_template_with_empty_boxes(browser_page):
    page, _ = browser_page("/maths/sandbox")
    expected = {
        "fraction": "\\frac{\\placeholder{}}{\\placeholder{}}",
        "sqrt": "\\sqrt{\\placeholder{}}",
        "cbrt": "\\sqrt[3]{\\placeholder{}}",
        "pm": "\\pm",
    }
    for name, latex in expected.items():
        page.eval_on_selector("#answer", "field => { field.value = ''; }")
        page.click(f"#toolbar [data-insert={name}]")
        assert answer(page) == latex
    page.eval_on_selector("#answer", "field => { field.value = ''; }")
    page.click("#toolbar [data-insert=fraction]")
    page.keyboard.type("x")
    page.click("#toolbar [data-insert=power]")
    page.keyboard.type("2")
    assert answer(page) == "\\frac{x^2}{\\placeholder{}}"


def test_a_fraction_inside_a_root_nests_and_arrows_and_tab_move_between_boxes(browser_page):
    page, _ = browser_page("/maths/sandbox")
    page.click("#toolbar [data-insert=sqrt]")
    page.click("#toolbar [data-insert=fraction]")
    assert answer(page) == "\\sqrt{\\frac{\\placeholder{}}{\\placeholder{}}}"
    page.keyboard.type("1")
    page.keyboard.press("Tab")
    page.keyboard.type("3")
    assert answer(page) == "\\sqrt{\\frac13}"
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    page.keyboard.type("+2")
    assert answer(page) == "\\sqrt{\\frac13}+2"
    # Tab goes forward through the boxes, Shift+Tab back.
    page.eval_on_selector("#answer", "field => { field.value = ''; }")
    page.click("#toolbar [data-insert=fraction]")
    page.keyboard.press("Tab")
    page.keyboard.type("b")
    page.keyboard.press("Shift+Tab")
    page.keyboard.type("a")
    assert answer(page) == "\\frac{a}{b}"


def test_typing_shortcuts_make_fractions_roots_powers_and_relations(browser_page):
    page, _ = browser_page("/maths/sandbox")

    def typed(keys: str) -> str:
        page.eval_on_selector("#answer", "field => { field.value = ''; }")
        page.click("#answer")
        page.keyboard.type(keys)
        return answer(page)

    assert typed("1/2") == "\\frac12"
    assert typed("sqrt").startswith("\\sqrt")
    assert typed("x^2") == "x^2"
    assert typed("x>=3") == "x\\ge3"
    assert typed("x<=3") == "x\\le3"
    assert typed("cbrt").startswith("\\sqrt[3]")
    assert typed("x+-2") == "x\\pm2"
    assert typed("x>inf") == "x>\\infty"
    assert typed("x<infty") == "x<\\infty"
    assert typed("in") == "in"  # two letters, never the set membership sign


def test_an_exponent_of_several_digits_stays_in_the_exponent_until_the_cursor_leaves(browser_page):
    page, _ = browser_page("/maths/sandbox")
    page.click("#answer")
    page.keyboard.type("x^12")
    assert answer(page) == "x^{12}"
    page.keyboard.press("ArrowRight")
    page.keyboard.type("y")
    assert answer(page) == "x^{12}y"


def test_the_on_screen_keyboard_never_appears(browser_page):
    page, _ = browser_page("/maths/sandbox")
    page.click("#answer")
    page.keyboard.type("12")
    assert page.evaluate("window.mathVirtualKeyboard.visible") is False
    assert page.evaluate("!document.querySelector('.ML__keyboard, .MLK__plate')") is True
    toggle = page.evaluate(
        "(() => { const t = document.querySelector('math-field').shadowRoot.querySelector('[part=virtual-keyboard-toggle]');"
        " return t ? t.getBoundingClientRect().width : 0; })()"
    )
    assert toggle == 0


def test_the_page_shows_how_the_server_read_the_answer_and_the_verdict(browser_page):
    page, _ = browser_page("/maths/sandbox?question=%5Csqrt%7B12%7D&expected=2%5Csqrt%7B3%7D&form=exact")
    page.click("#answer")
    page.keyboard.type("sqrt")
    page.keyboard.type("12")
    settle(page, "wrong form")
    assert page.inner_text("#verdict") == "right value, wrong form: simplify the root, as in 2\\sqrt{3}"
    assert "root2(12)" in page.inner_text("#read")
    page.eval_on_selector("#answer", "field => { field.value = '2\\\\sqrt{3}'; }")
    page.fill("#expected", "2\\sqrt{3}")
    settle(page, "right", exact=True)
    assert page.get_attribute("#verdict", "data-kind") == "right"
    page.select_option("#form", "decimal:2")
    settle(page, "as a decimal to 2 places")
    # An unfinished box is shown as unreadable, not as a verdict.
    page.eval_on_selector("#answer", "field => { field.value = ''; }")
    page.click("#toolbar [data-insert=fraction]")
    settle(page, "cannot read")
    assert page.get_attribute("#verdict", "data-kind") == "error"


def test_the_question_is_drawn_as_maths(browser_page):
    page, _ = browser_page("/maths/sandbox?question=%5Cfrac%7B3%7D%7B4%7D")
    assert page.query_selector("#question .ML__mathit, #question .ML__base, #question .ML__fraction") is not None
    assert "\\frac" not in page.inner_text("#question")


def test_everything_loads_from_the_policy_service_with_the_network_blocked(browser_page, maths_server):
    page, requests = browser_page("/maths/sandbox?question=x&expected=%5Cfrac%7B1%7D%7B2%7D")
    page.click("#toolbar [data-insert=fraction]")
    page.keyboard.type("1")
    page.keyboard.press("Tab")
    page.keyboard.type("2")
    settle(page, "right", exact=True)
    assert requests.blocked == []
    assert all(url.startswith(maths_server) for url in requests)
    # The fonts the maths is drawn in came from the service too.
    assert any("/maths/assets/fonts/KaTeX_Main-Regular.woff2" in url for url in requests)
    assert page.evaluate("document.fonts.check('1em KaTeX_Main')") is True
