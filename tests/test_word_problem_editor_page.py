"""S050.7: the word problem pool page in a headless browser, with the real MathLive maths boxes, against the real service.

The portal's own Vitest tests run in jsdom, where a maths box is a stand-in. This drives the built portal on the
parent port, over HTTPS with a throwaway certificate, so what it shows of the maths library is the real thing.
The same build also shows whether the portal's stylesheet as a whole reaches the page: the theme's role properties
are set on the sign-in page and the editor's maths boxes are drawn with their borders.
"""

import datetime
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from maths_browser import chromium  # noqa: E402,F401  (fixture)
from word_pools import COINS, SPHERE, pool, write_pool  # noqa: E402

PORTAL = ROOT / "policy" / "portal"
VITE = PORTAL / "node_modules" / ".bin" / "vite"
PASSWORD = "s3cret-pass-word"
POLICY = """\
timezone: Australia/Sydney
entry: entry
client_groups:
  younger:
    addresses: ["192.0.2.40"]
include:
  - tasks.d
rule_sets:
  entry:
    - condition: always
      when_true: { action: allow }
"""
TASK = "tasks:\n  word_problems:\n    problems:\n      group: younger\n      body:\n        pools: [Grade 9]\n"


def _certificate(directory: Path) -> tuple[Path, Path]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=2)).sign(key, hashes.SHA256())
    )
    key_file, cert_file = directory / "key.pem", directory / "cert.pem"
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    cert_file.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    return key_file, cert_file


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    """The decisions app with a word problem pool and the built portal, on a local HTTPS port."""
    uvicorn = pytest.importorskip("uvicorn")
    pytest.importorskip("cryptography")
    if shutil.which("node") is None or not VITE.is_file():
        pytest.skip("needs node and the portal's npm packages: run make portal-deps")
    tmp = tmp_path_factory.mktemp("editor")
    built = tmp / "dist"
    done = subprocess.run([str(VITE), "build", "--outDir", str(built), "--emptyOutDir"], cwd=PORTAL, capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    config = tmp / "config"
    (config / "tasks.d").mkdir(parents=True)
    (config / "policy.yaml").write_text(POLICY, encoding="utf-8")
    (config / "tasks.d" / "word.yaml").write_text(TASK, encoding="utf-8")
    write_pool(config, pool(COINS, SPHERE, name="Grade 9"), "grade-9.yaml")
    data = tmp / "data"
    shutil.copytree(os.environ["DAYWARDEN_DATA_DIR"], data)
    patch = pytest.MonkeyPatch()
    for name, value in {
        "DAYWARDEN_DATA_DIR": str(data), "POLICY_FILE": str(config / "policy.yaml"), "POLICY_DB": str(tmp / "policy.sqlite3"),
        "DECISION_LOG": str(tmp / "decisions.jsonl"), "PORTAL_DIR": str(built), "PARENT_NAMES": "localhost", "POLICY_PORT": "8084",
    }.items():
        patch.setenv(name, value)
    from policy.accounts import Accounts
    from policy.app import create_app
    from policy.store import PolicyStore

    with PolicyStore(tmp / "policy.sqlite3") as store:
        Accounts(store.connection).set_password("ada", PASSWORD)
    key_file, cert_file = _certificate(tmp)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    running: list = []

    def serve() -> None:
        # The app's SQLite connection belongs to the thread that makes it, so the server thread makes the app.
        app = create_app()
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, ssl_keyfile=str(key_file), ssl_certfile=str(cert_file), log_level="error"))
        running.append(server)
        server.run()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    for _ in range(400):
        if running and running[0].started:
            break
        time.sleep(0.05)
    server = running[0]
    yield {"base": f"https://127.0.0.1:{port}", "pool": config / "word_problem_pools" / "grade-9.yaml"}
    server.should_exit = True
    thread.join(timeout=10)
    patch.undo()


@pytest.fixture
def editor(chromium, service):
    context = chromium.new_context(ignore_https_errors=True, viewport={"width": 1300, "height": 1000})
    page = context.new_page()
    outside: list[str] = []
    errors: list[str] = []
    base = service["base"]
    page.on("pageerror", lambda error: errors.append(str(error)))

    def route(handler):
        if handler.request.url.startswith(base) or handler.request.url.startswith("data:"):
            handler.continue_()
        else:
            outside.append(handler.request.url)
            handler.abort()

    page.route("**/*", route)
    page.goto(f"{base}/parent/login")
    page.get_by_label("Username").fill("ada")
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Login").click()
    page.wait_for_url(f"{base}/parent/**")
    page.goto(f"{base}/parent/assets/word-problem-pools/grade-9")
    page.get_by_role("button", name="Eason has 16 coins").click()
    page.wait_for_selector("math-field")
    yield page, service, outside, errors
    context.close()


# What a style shows: an element's background, border style and background image. A role property that the theme
# does not define makes the declaration that uses it invalid, so the element falls back to no background and no border.
LOOK = """(selector) => {
  const style = getComputedStyle(document.querySelector(selector));
  return {background: style.backgroundColor, border: style.borderTopStyle, image: style.backgroundImage};
}"""
NO_BACKGROUND = "rgba(0, 0, 0, 0)"


def test_the_sign_in_page_is_drawn_with_the_themes_colours_borders_and_logo(chromium, service):
    context = chromium.new_context(ignore_https_errors=True)
    page = context.new_page()
    page.goto(f"{service['base']}/parent/login")
    page.get_by_label("Username").wait_for()
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--content-bg').trim()") != ""
    assert page.evaluate(LOOK, ".signin")["background"] != NO_BACKGROUND
    panel = page.evaluate(LOOK, ".signin-panel")
    assert panel["background"] != NO_BACKGROUND and panel["border"] == "solid"
    assert "logo" in page.evaluate(LOOK, ".signin-logo")["image"]
    assert page.evaluate(LOOK, ".signin-form input")["border"] == "solid"
    context.close()


def test_the_editors_maths_boxes_have_the_input_border_and_background(editor):
    page, _service, _outside, _errors = editor
    box = page.evaluate(LOOK, "math-field")
    assert box["border"] == "solid" and box["background"] != NO_BACKGROUND


def _boxes_are_drawn(page) -> bool:
    return page.evaluate("[...document.querySelectorAll('math-field')].every((box) => box.shadowRoot && box.shadowRoot.querySelector('.ML__latex'))")


def test_the_maths_boxes_are_the_real_library_with_rendered_maths_and_nothing_loads_from_outside(editor):
    page, _service, outside, errors = editor
    page.wait_for_function("document.querySelector('math-field').shadowRoot && document.querySelector('math-field').shadowRoot.querySelector('.ML__latex')")
    assert _boxes_are_drawn(page)
    assert page.evaluate("document.querySelector('math-field').shadowRoot.querySelector('.ML__frac, .ML__mfrac') !== null")
    assert page.evaluate("document.querySelector('math-field').value") == COINS["equations"][0]
    assert outside == [] and errors == []


def test_editing_a_maths_box_and_saving_with_ctrl_s_writes_the_latex_to_the_pool_file(editor):
    page, service, _outside, _errors = editor
    box = page.locator("math-field").first
    box.click()
    page.wait_for_function("document.activeElement.tagName === 'MATH-FIELD'")
    page.keyboard.press("Control+a")
    page.keyboard.type("d=10")
    page.get_by_text("Unsaved changes").wait_for()
    page.keyboard.press("Control+s")
    page.get_by_text("Saved Grade 9.").wait_for()
    written = yaml.safe_load(service["pool"].read_text(encoding="utf-8"))["problems"][0]
    assert written["equations"] == ["d=10"]
    written["equations"] = COINS["equations"]
    assert written == COINS


def test_changing_the_coins_variable_to_9_shows_the_servers_error_under_variables_and_blocks_save(editor):
    page, service, _outside, _errors = editor
    before = service["pool"].read_text(encoding="utf-8")
    page.get_by_label("Number").first.fill("9")
    page.get_by_text("The equations' solution is d = 10.").wait_for()
    assert page.get_by_role("group", name="Variables").get_by_text("The equations' solution is d = 10.").count() == 1
    assert page.get_by_role("button", name="Save").is_disabled()
    assert service["pool"].read_text(encoding="utf-8") == before
