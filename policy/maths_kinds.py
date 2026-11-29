"""The maths task types, by type name.

Each is a ``policy.maths_quiz.Kind``. To add a maths task type, build its ``Kind`` and give it a line in
``KINDS``. The policy loader, the child's task page, and the quiz page all work from this table, so
nothing else needs to know the new type.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from policy import maths_equations, maths_exponents, maths_inequalities
from policy.maths_quiz import Kind, Settings, parse_settings

KINDS: dict[str, Kind] = {
    maths_equations.EQUATIONS: maths_equations.KIND,
    maths_exponents.EXPONENTS: maths_exponents.KIND,
    maths_inequalities.INEQUALITIES: maths_inequalities.KIND,
}


def check_bodies() -> dict[str, Callable[[Mapping], Settings]]:
    """Return a body checker for each maths task type, as the policy loader wants them."""
    return {name: (lambda body, kind=kind: parse_settings(kind, body)) for name, kind in KINDS.items()}
