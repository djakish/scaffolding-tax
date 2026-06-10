"""Agent configuration registry."""

from __future__ import annotations

CONFIGS = ("minimal", "bloated", "crew")


def get_runner(name: str):
    if name == "minimal":
        from . import minimal

        return minimal.run
    if name == "bloated":
        from . import bloated

        return bloated.run
    if name == "crew":
        from . import crew

        return crew.run
    raise KeyError(f"unknown config {name!r}. Known: {CONFIGS} (plus 'golden').")
