"""Vercel entrypoint: Vercel looks for a FastAPI instance named `app` in main.py."""

import os
from pathlib import Path
import tempfile

from copilot.api import create_app

# shortcut: Vercel can only write to the temp folder, and it is wiped when the
# instance stops. Move to a hosted database when this data must be kept.
TEMP = Path(tempfile.gettempdir())

# Set before create_app reads it, and over any local value copied from .env.
os.environ["DB_PATH"] = str(TEMP / "quickbasket.db")

app = create_app(log_path=TEMP / "copilot.jsonl")
