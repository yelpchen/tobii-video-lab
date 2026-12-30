from pathlib import Path
from functools import lru_cache
import sys
import yaml


ROOT = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
ICON = ROOT / "assets" / "TobiiVideoLab.ico"


@lru_cache
def defaults():
    return yaml.safe_load((ROOT/"configs/default_config.yaml").read_text(encoding="utf-8"))
