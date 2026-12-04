"""CPU vs GPU SFINCS validation and empirical diagnostics."""

__all__ = [
    "compare_runs",
    "write_validation_outputs",
    "run_empirical_benchmark",
]


def __getattr__(name: str):
    if name in {"compare_runs", "write_validation_outputs"}:
        from . import compare_runs as mod

        return getattr(mod, name)
    if name in {"run_empirical_benchmark"}:
        from . import nyc_empirical_validation as mod

        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
