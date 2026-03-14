"""Gerenciamento de configuração do LoRa IoT Dashboard."""
import json
import os
import sys
import uuid
from dataclasses import dataclass, field, asdict
from typing import List


def get_app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = get_app_dir()
CONFIG_PATH = os.path.join(APP_DIR, "lora_config.json")


@dataclass
class SensorConfig:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = "Novo Sensor"
    key: str = ""
    firebase_doc: str = ""
    unit: str = ""
    color: str = "#64ffda"
    min_ideal: float = 0.0
    max_ideal: float = 100.0
    min_warning: float = -10.0
    max_warning: float = 110.0


@dataclass
class AppConfig:
    serial_port: str = ""
    baud_rate: int = 115200
    firebase_cred_path: str = ""
    data_prefix: str = "SENSOR_DATA:"
    history_hours: int = 24
    sensors: List[SensorConfig] = field(default_factory=list)
    window_width: int = 1400
    window_height: int = 900


def default_config() -> AppConfig:
    parent = os.path.dirname(APP_DIR)
    cred_file = os.path.join(
        parent, "loradashboard-1b634-firebase-adminsdk-fbsvc-ffba709644.json"
    )
    if not os.path.exists(cred_file):
        cred_file = ""

    return AppConfig(
        baud_rate=115200,
        data_prefix="SENSOR_DATA:",
        firebase_cred_path=cred_file,
        sensors=[
            SensorConfig(
                id="ph", name="Sensor pH", key="PH",
                firebase_doc="sensorPH", unit="pH", color="#64ffda",
                min_ideal=6.5, max_ideal=7.5, min_warning=6.0, max_warning=8.0,
            ),
            SensorConfig(
                id="temp", name="Sensor Temperatura", key="TEMP",
                firebase_doc="sensorTemperatura", unit="\u00b0C", color="#ff6b6b",
                min_ideal=20.0, max_ideal=30.0, min_warning=15.0, max_warning=35.0,
            ),
        ],
    )


def save_config(config: AppConfig):
    data = {
        "serial_port": config.serial_port,
        "baud_rate": config.baud_rate,
        "firebase_cred_path": config.firebase_cred_path,
        "data_prefix": config.data_prefix,
        "history_hours": config.history_hours,
        "window_width": config.window_width,
        "window_height": config.window_height,
        "sensors": [asdict(s) for s in config.sensors],
    }
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def load_config() -> AppConfig:
    if not os.path.exists(CONFIG_PATH):
        cfg = default_config()
        save_config(cfg)
        return cfg
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        sensors_data = data.pop("sensors", [])
        sensors = [SensorConfig(**s) for s in sensors_data]
        return AppConfig(**data, sensors=sensors)
    except Exception:
        return default_config()
