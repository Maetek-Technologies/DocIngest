"""The DocIngest version, read once from the installed package metadata.

`pyproject.toml` is the single source of truth. The API, `GET /v1/config`,
telemetry and the web UI all report this value.
"""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version


def get_version() -> str:
    try:
        return _pkg_version("docingest")
    except PackageNotFoundError:
        return "unknown"


__version__ = get_version()
