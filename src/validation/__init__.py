"""CPU vs GPU SFINCS validation and timestep diagnostics."""

__all__ = ["compare_runs", "write_validation_outputs"]


def __getattr__(name: str):
    if name in __all__:
        from . import compare_runs as mod

        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
