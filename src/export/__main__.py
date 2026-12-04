"""Allow ``python -m src.export`` and ``python -m src.export.cloud_native_export``."""

from .cloud_native_export import main

raise SystemExit(main())
