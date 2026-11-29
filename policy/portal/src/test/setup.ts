import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// make test runs these files in parallel beside Docker, where a page change and its loader can take over a second.
configure({ asyncUtilTimeout: 5000 });

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

// MathLive needs a real browser. Under jsdom a maths box is this stand-in, which holds its LaTeX in ``value``
// and says so with an input event, as the real field does. The real field is driven in a browser by the Python tests.
if (typeof customElements !== "undefined" && !customElements.get("math-field")) {
  customElements.define(
    "math-field",
    class extends HTMLElement {
      value = "";
    },
  );
}
