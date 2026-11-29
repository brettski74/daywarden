/**
 * The maths box's library (S050.7): the bundled MathLive of S050.1, which the portal's maths drawing (S050.6, ``maths.ts``)
 * already loads from the parent port. A maths box also needs its element defined, which the loader waits for.
 */
import { loadMaths } from "./maths";

/** Whether the maths box element is defined, which it is once the library has loaded. */
export function isDefined(): boolean {
  return typeof customElements !== "undefined" && customElements.get("math-field") !== undefined;
}

/** Load the library, and settle when the element is defined. Rejects when the library cannot be loaded. */
export async function loadMathLive(): Promise<void> {
  if (isDefined()) return;
  const library = await loadMaths();
  if (library.MathfieldElement) (library.MathfieldElement as { soundsDirectory?: string | null }).soundsDirectory = null;
  await customElements.whenDefined("math-field");
}
