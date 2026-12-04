"""Earth2Studio atmospheric forcing for the NYC Flood Susceptibility Decision Desk."""

__all__ = ["Earth2ForcingConfig", "run_forcing_pipeline"]


def __getattr__(name: str):
    if name in __all__:
        from . import earth2_pipeline as _m

        return getattr(_m, name)
    raise AttributeError(name)
