import re
from pathlib import Path
from typing import Dict, Any


_LANG_PATTERN = re.compile(r"\((ES|EN|ALL)\)\s*$", re.IGNORECASE)
_FORBIDDEN = re.compile(r'[<>:"/\\|?*]')


def load_env(env_path: Path) -> Dict[str, Any]:
    raw: Dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        raw[key.strip()] = value.strip()

    scans = [s.strip() for s in raw.get("SCANS", "").split(";") if s.strip()]
    tolerance = int(raw.get("MTIME_TOLERANCE", "2"))

    return {
        "SOURCE_ROOT": raw["SOURCE_ROOT"],
        "TARGET_ROOT": raw["TARGET_ROOT"],
        "SCANS": scans,
        "MTIME_TOLERANCE": tolerance,
    }


def detect_language(scan_folder_name: str) -> str:
    m = _LANG_PATTERN.search(scan_folder_name)
    if not m:
        return "unk"
    return m.group(1).lower()


def sanitize_folder_name(name: str) -> str:
    return _FORBIDDEN.sub("", name)
