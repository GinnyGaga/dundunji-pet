from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

DEFAULT_BODY_COLOR = "#FFF29C"

COLOR_PRESETS: tuple[tuple[str, str], ...] = (
    ("奶油黄", "#FFF29C"),
    ("奶白色", "#F7F4EC"),
    ("樱花粉", "#FFC8D9"),
    ("蜜桃橘", "#FFD0A3"),
    ("薄荷绿", "#BCEFD5"),
    ("天空蓝", "#BBE3FF"),
    ("香芋紫", "#D9C5FF"),
    ("小黑鸡", "#464A54"),
)

_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def normalize_hex_color(value: object, default: str = DEFAULT_BODY_COLOR) -> str:
    if isinstance(value, str):
        cleaned = value.strip()
        if _HEX_COLOR_RE.match(cleaned):
            return cleaned.upper()
    return default


def color_preset_name(hex_color: str) -> Optional[str]:
    norm = normalize_hex_color(hex_color)
    for name, code in COLOR_PRESETS:
        if code.upper() == norm:
            return name
    return None


def _default_config_path() -> Path:
    project_root = Path(__file__).resolve().parent.parent
    local_path = project_root / "pet_config.json"
    try:
        project_root.mkdir(parents=True, exist_ok=True)
        if os.access(project_root, os.W_OK):
            return local_path
    except OSError:
        pass
    appdata = Path(os.environ.get("APPDATA", Path.home())) / "DundunChicken"
    appdata.mkdir(parents=True, exist_ok=True)
    return appdata / "pet_config.json"


@dataclass
class PetConfig:
    reminder_interval_minutes: int = 45
    base_size: int = 132
    dance_scale: float = 1.9
    sound_enabled: bool = True
    always_on_top: bool = True
    show_bubble: bool = True
    body_color: str = DEFAULT_BODY_COLOR
    last_x: Optional[int] = None
    last_y: Optional[int] = None

    @staticmethod
    def _coerce_optional_int(value: object) -> Optional[int]:
        if value is None or isinstance(value, bool):
            return None
        try:
            return int(round(float(value)))  # type: ignore[arg-type]
        except (ValueError, TypeError):
            return None

    def clamp(self) -> "PetConfig":
        self.reminder_interval_minutes = max(1, min(240, int(self.reminder_interval_minutes)))
        self.base_size = max(84, min(220, int(self.base_size)))
        self.dance_scale = max(1.2, min(4.0, round(float(self.dance_scale), 2)))
        self.sound_enabled = bool(self.sound_enabled)
        self.always_on_top = bool(self.always_on_top)
        self.show_bubble = bool(self.show_bubble)
        self.body_color = normalize_hex_color(self.body_color)
        self.last_x = self._coerce_optional_int(self.last_x)
        self.last_y = self._coerce_optional_int(self.last_y)
        return self

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "PetConfig":
        cfg_path = path or _default_config_path()
        if not cfg_path.exists():
            return cls().clamp()
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return cls().clamp()
            allowed = {f.name for f in cls.__dataclass_fields__.values()}
            filtered = {k: v for k, v in raw.items() if k in allowed}
            return cls(**filtered).clamp()
        except (OSError, ValueError, TypeError):
            return cls().clamp()

    def save(self, path: Optional[Path] = None) -> None:
        self.clamp()
        cfg_path = path or _default_config_path()
        try:
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(
                json.dumps(asdict(self), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass
