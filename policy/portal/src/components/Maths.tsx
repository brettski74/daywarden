import { useEffect, useRef } from "react";
import { loadMaths } from "../maths";

/**
 * LaTeX drawn as maths by the child's pages' own library, MathLive (S050.6).
 *
 * Until the library has loaded, or when it cannot be fetched, the LaTeX shows as text, so nothing is lost. The LaTeX is
 * also the accessible name of the drawing, since the drawing is a tree of spans.
 */
export function Maths({ latex, block = false }: { latex: string; block?: boolean }) {
  const box = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    let current = true;
    const element = box.current;
    if (!element) return;
    element.textContent = latex;
    loadMaths().then(
      (library) => {
        if (current && box.current) {
          box.current.innerHTML = library.convertLatexToMarkup(latex);
          box.current.dataset.drawn = "true";
        }
      },
      () => undefined,
    );
    return () => {
      current = false;
      delete element.dataset.drawn;
    };
  }, [latex]);
  return <span ref={box} className={block ? "maths maths-block" : "maths"} role="math" aria-label={latex} data-latex={latex} />;
}
