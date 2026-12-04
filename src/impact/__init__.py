"""NYC flood susceptibility and impact scoring."""

__all__ = ["score_scenario", "load_scenario_config", "run_susceptibility", "resolve_vector_paths"]


def __getattr__(name: str):
    if name in __all__:
        from . import nyc_susceptibility as mod

        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
