import json
import os
from pathlib import Path

ROOT = Path(__file__).parent.parent
CONFIG_PATH = ROOT / "config.json"

def load_config() -> dict:
    cfg = {}
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    # Env vars override file values
    if os.getenv("GLPI_URL"):
        cfg["glpi_url"] = os.getenv("GLPI_URL")
    if os.getenv("APP_TOKEN"):
        cfg["app_token"] = os.getenv("APP_TOKEN")
    return cfg

def save_config(data: dict):
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            current = json.load(f)
    else:
        current = {}
    current.update(data)
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=2, ensure_ascii=False)
    except OSError:
        pass  # Filesystem read-only en cloud (Railway/Render)
