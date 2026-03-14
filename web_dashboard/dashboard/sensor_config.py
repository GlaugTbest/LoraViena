"""
Leitor de configuração de sensores — lê app_config.json.
Usado pelo Django e pelo serial_bridge.
"""
import json
import logging
from pathlib import Path

logger = logging.getLogger("dashboard")

CONFIG_PATH = Path(__file__).resolve().parent.parent / "app_config.json"

_cache = None
_cache_mtime = 0


def _load():
    """Carrega config do disco, com cache simples baseado em mtime."""
    global _cache, _cache_mtime

    try:
        mtime = CONFIG_PATH.stat().st_mtime
    except FileNotFoundError:
        logger.warning("app_config.json não encontrado — usando defaults")
        return _defaults()

    if _cache is not None and mtime == _cache_mtime:
        return _cache

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    _cache = data
    _cache_mtime = mtime
    return data


def _defaults():
    return {
        "django_port": 8000,
        "firebase_cred_path": "",
        "serial_port": "",
        "baud_rate": 115200,
        "data_prefix": "SENSOR_DATA:",
        "sensors": [],
    }


def get_sensors() -> list[dict]:
    """Retorna lista de configurações de sensores."""
    return _load().get("sensors", [])


def get_config() -> dict:
    """Retorna configuração completa."""
    return _load()


def get_sensor_by_key(key: str) -> dict | None:
    """Busca sensor pelo campo 'key' (ex: 'PH', 'TEMP')."""
    for s in get_sensors():
        if s.get("key") == key:
            return s
    return None
