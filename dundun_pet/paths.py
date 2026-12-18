from __future__ import annotations

import os
import sys
from pathlib import Path


def app_data_dir() -> Path:
    """Keep frozen-app settings and logs outside PyInstaller's temporary bundle."""
    if not getattr(sys, "frozen", False):
        project_root = Path(__file__).resolve().parent.parent
        try:
            if os.access(project_root, os.W_OK):
                return project_root
        except OSError:
            pass
    appdata = Path(os.environ.get("APPDATA", Path.home())) / "DundunChicken"
    appdata.mkdir(parents=True, exist_ok=True)
    return appdata
