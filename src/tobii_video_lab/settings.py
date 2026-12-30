from pathlib import Path
from functools import lru_cache
import sys
import yaml


@lru_cache
def defaults():
    root=Path(sys._MEIPASS) if getattr(sys,"frozen",False) else Path(__file__).resolve().parents[2]
    return yaml.safe_load((root/"configs/default_config.yaml").read_text(encoding="utf-8"))
