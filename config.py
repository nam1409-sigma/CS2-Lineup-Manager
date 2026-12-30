"""Application-wide paths and defaults."""
from pathlib import Path

APP_NAME = "CS2 Utility Overlay"
ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
GSI_HOST = "127.0.0.1"
GSI_PORT = 3000
GSI_URI = f"http://{GSI_HOST}:{GSI_PORT}/"
GSI_CFG_NAME = "gamestate_integration_utility_hud.cfg"
