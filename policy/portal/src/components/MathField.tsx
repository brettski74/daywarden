import { createElement, useEffect, useRef, useState } from "react";
import { isDefined, loadMathLive } from "../mathLive";

type Field = HTMLElement & {
  value: string;
  mathVirtualKeyboardPolicy?: string;
  menuItems?: unknown[];
  smartSuperscript?: boolean;
  inlineShortcuts?: Record<string, unknown>;
};

type Props = {
  /** The maths as LaTeX. */
  value: string;
  onChange: (latex: string) => void;
  label: string;
  invalid?: boolean;
  changed?: boolean;
  /** Which box it is, for the page's own focus handling. */
  focusKey?: string;
};

/**
 * A box for maths, written in LaTeX and shown as rendered maths: the same MathLive field the child's page has.
 * The on-screen keyboard and the menu stay out of the way, as there.
 */
export function MathField({ value, onChange, label, invalid, changed, focusKey }: Props) {
  const field = useRef<Field>(null);
  const first = useRef(value);
  const latest = useRef(onChange);
  latest.current = onChange;
  const [ready, setReady] = useState(isDefined());

  useEffect(() => {
    if (ready) return;
    let cancelled = false;
    loadMathLive().then(
      () => !cancelled && setReady(true),
      () => undefined,
    );
    return () => {
      cancelled = true;
    };
  }, [ready]);

  useEffect(() => {
    const box = field.current;
    if (!box || !ready) return;
    box.mathVirtualKeyboardPolicy = "manual";
    box.menuItems = [];
    // A many-digit exponent stays in the exponent until an arrow key or the mouse moves out.
    box.smartSuperscript = false;
    // "inf" types infinity and "in" types two letters, not the set membership sign, as on the child's pages.
    const shortcuts: Record<string, unknown> = { ...(box.inlineShortcuts ?? {}), inf: "\\infty" };
    delete shortcuts.in;
    box.inlineShortcuts = shortcuts;
    if (box.value !== value) box.value = value;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready]);

  useEffect(() => {
    const box = field.current;
    if (box && ready && box.value !== value) box.value = value;
  }, [value, ready]);

  useEffect(() => {
    const box = field.current;
    if (!box) return;
    const read = () => latest.current(box.value ?? "");
    box.addEventListener("input", read);
    return () => box.removeEventListener("input", read);
  }, []);

  return createElement("math-field", {
    ref: field,
    class: "maths-box",
    "aria-label": label,
    "aria-invalid": invalid ? "true" : undefined,
    "data-changed": changed ? "" : undefined,
    "data-focus": focusKey,
    children: first.current,
  });
}
