"""A headless browser and a local server for pages that hold a MathLive field.

The page harness (``page_harness.js``) runs a page's script in a stub DOM, and MathLive cannot
run there. A page with a field is driven in a real headless Chromium through Playwright instead.
Both are in ``requirements-dev.txt`` and the browser is fetched by ``.venv/bin/playwright install
chromium``. Neither goes into the container image. ``browser_page`` skips the test when the
package or the browser is missing, as the node tests skip without node.

Typical use, from a test::

    def test_something(browser_page):
        page, errors = browser_page("/maths/sandbox")
        page.click("#toolbar [data-insert=fraction]")
        ...
"""

from __future__ import annotations

import socket
import threading
import time

import pytest


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture(scope="session")
def maths_server():
    """The maths routes on a throwaway app, on a free local port."""
    pytest.importorskip("fastapi")
    uvicorn = pytest.importorskip("uvicorn")
    from fastapi import FastAPI

    from policy import maths_page

    app = FastAPI()
    maths_page.register(app)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(scope="module")
def chromium():
    # Module scope, never session: the sync Playwright driver keeps an asyncio loop running on the
    # main thread while it is open, and every later test that calls asyncio.run() would fail.
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as driver:
        try:
            browser = driver.chromium.launch()
        except sync_api.Error as problem:
            pytest.skip(f"needs the Playwright browser: run .venv/bin/playwright install chromium ({problem})")
        yield browser
        browser.close()


@pytest.fixture
def browser_page(chromium, maths_server):
    """Open ``path`` on the local server. Returns (page, requests) where requests lists every URL asked for.

    Any request to a host other than the server is aborted and also recorded in ``requests.blocked``,
    which stands in for a child computer whose network is blocked except for the policy service.
    """
    context = chromium.new_context()
    opened = []

    class Requests(list):
        blocked: list[str]

    def open_page(path: str):
        requests = Requests()
        requests.blocked = []
        page = context.new_page()
        page.on("pageerror", lambda error: requests.blocked.append(f"page error: {error}"))

        def route(handler):
            if handler.request.url.startswith(maths_server) or handler.request.url.startswith("data:"):
                requests.append(handler.request.url)
                handler.continue_()
            else:
                requests.blocked.append(handler.request.url)
                handler.abort()

        page.route("**/*", route)
        page.goto(maths_server + path)
        page.wait_for_selector("html[data-ready]")
        opened.append(page)
        return page, requests

    yield open_page
    context.close()
