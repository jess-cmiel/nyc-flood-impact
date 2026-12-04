"""Visualization helpers for flood/susceptibility inspection."""

__all__ = ["create_preview_map"]


def __getattr__(name: str):
    if name in __all__:
        from . import map_preview as mod

        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
