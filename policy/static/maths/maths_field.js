// The maths answer field the child's maths pages share. Loaded after mathlive.min.js.
//
//   mathsField.render(element, latex)         draws LaTeX as maths, with no field and no network
//   mathsField.attach(mathField, toolbar)     sets up a <math-field> and wires a toolbar's buttons
//
// A toolbar button names its template in data-insert. The templates are in mathsField.TEMPLATES.
// #? is an empty box the cursor can move to. #@ is the letter or number before the cursor, so a
// power button after "x" makes x^[ ]. Everything loads from /maths/assets/ on the policy service.
(function () {
  "use strict";
  const ASSETS = "/maths/assets/";
  const TEMPLATES = {
    fraction: "\\frac{#?}{#?}",
    sqrt: "\\sqrt{#?}",
    cbrt: "\\sqrt[3]{#?}",
    power: "#@^{#?}",
    pm: "\\pm",
  };

  // Fonts and sounds come from the policy service, never a CDN.
  MathLive.MathfieldElement.fontsDirectory = ASSETS + "fonts";
  MathLive.MathfieldElement.soundsDirectory = null;

  // MathLive's own typing shortcuts, changed for these pages: "inf" types infinity, and "in" no longer types the
  // set membership sign, which no maths task here uses. A later page that needs it can put it back.
  function shortcuts(defaults) {
    const changed = { ...defaults, inf: "\\infty" };
    delete changed.in;
    return changed;
  }

  function render(element, latex) {
    element.innerHTML = MathLive.convertLatexToMarkup(latex);
  }

  function attach(field, toolbar) {
    // The on-screen keyboard, its toggle, and the menu stay out of the way.
    field.mathVirtualKeyboardPolicy = "manual";
    field.menuItems = [];
    field.smartFence = true;
    // An exponent of more than one digit, such as x^12, stays in the exponent until an arrow key or the mouse
    // moves the cursor out. MathLive would otherwise leave the exponent after its first digit.
    field.smartSuperscript = false;
    field.inlineShortcuts = shortcuts(field.inlineShortcuts);
    field.setAttribute("aria-label", "Your answer");
    if (toolbar) {
      toolbar.addEventListener("mousedown", (event) => {
        // Pressing a button must not take the cursor out of the field.
        if (event.target.closest("button")) event.preventDefault();
      });
      toolbar.addEventListener("click", (event) => {
        const button = event.target.closest("button[data-insert]");
        if (!button) return;
        field.executeCommand(["insert", TEMPLATES[button.dataset.insert], { format: "latex", selectionMode: "placeholder" }]);
        field.focus();
      });
    }
  }

  window.mathsField = { TEMPLATES, render, attach, shortcuts };
})();
