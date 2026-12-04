"""Cloud-native export utilities for SFINCS map outputs."""

__all__ = ["export_cloud_native", "validate_exports"]


def __getattr__(name: str):
    if name in __all__:
        from . import cloud_native_export

        return getattr(cloud_native_export, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
