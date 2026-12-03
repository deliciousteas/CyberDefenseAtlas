"""Repository-owned code and resource locations; no network or credential reads."""
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIRECTORY = REPOSITORY_ROOT/'backend'
APP_DIRECTORY = BACKEND_DIRECTORY/'app'
CONFIG_DIRECTORY = APP_DIRECTORY/'config'
SITE_REFERENCE_DIRECTORY = CONFIG_DIRECTORY/'sites_reference_config'


def repository_path(path):
    """Resolve a relative CLI path against the repository root."""
    return (REPOSITORY_ROOT/Path(path)).resolve()
