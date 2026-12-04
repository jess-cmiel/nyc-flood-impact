"""NVIDIA-ready compute abstraction with automatic Mac CPU fallback."""

from .backend import ComputeContext, get_compute_context
from .remote_worker import RemoteAlienwareClient, create_app

__all__ = [
    "ComputeContext",
    "get_compute_context",
    "RemoteAlienwareClient",
    "create_app",
]
