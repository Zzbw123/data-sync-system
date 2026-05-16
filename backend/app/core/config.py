"""Backend configuration kept intentionally small for the first version."""

from __future__ import annotations

import os
from pathlib import Path


def get_project_root() -> Path:
    """Return the repository root used by the backend."""

    configured_root = os.getenv("MCM_DATAOPS_ROOT")
    if configured_root:
        return Path(configured_root).expanduser().resolve()
    return Path(__file__).resolve().parents[3]


PROJECT_ROOT = get_project_root()
STORAGE_DIR = PROJECT_ROOT / "storage"
DATABASE_PATH = STORAGE_DIR / "mcm_evidence_chain.db"
DATA_UPLOADS_DIR = STORAGE_DIR / "uploads" / "datasets"
EXPERIMENT_UPLOADS_DIR = STORAGE_DIR / "uploads" / "experiments"
EXPERIMENTS_DIR = PROJECT_ROOT / "experiments"
REPORTS_DIR = PROJECT_ROOT / "reports"
CHARTS_DIR = STORAGE_DIR / "charts"
ENVIRONMENT = os.getenv("ENV", os.getenv("APP_ENV", "development")).lower()
AUTH_REQUIRED = os.getenv("AUTH_REQUIRED", "false").strip().lower() in {"1", "true", "yes", "on"}
CHARTS_ENABLED = os.getenv("CHARTS_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-only-change-me-please-set-JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))
INITIAL_ADMIN_USERNAME = os.getenv("MCM_INITIAL_ADMIN_USERNAME", os.getenv("MCM_ADMIN_USERNAME", ""))
INITIAL_ADMIN_EMAIL = os.getenv("MCM_INITIAL_ADMIN_EMAIL", os.getenv("MCM_ADMIN_EMAIL", ""))
INITIAL_ADMIN_PASSWORD = os.getenv("MCM_INITIAL_ADMIN_PASSWORD", os.getenv("MCM_ADMIN_PASSWORD", ""))
DEFAULT_PROJECT_ID = os.getenv("MCM_DEFAULT_PROJECT_ID", "default")
DEFAULT_PROJECT_NAME = os.getenv("MCM_DEFAULT_PROJECT_NAME", "默认项目")
