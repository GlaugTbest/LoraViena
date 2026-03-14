"""
Management command: ponte serial ↔ Firebase.
Lê dados do receptor LoRa via serial e envia ao Firestore.
Suporta sensores dinâmicos via app_config.json.

Uso:
    python manage.py serial_bridge
    python manage.py serial_bridge --port COM3 --baud 115200
"""
import logging
import sys

import serial
import serial.tools.list_ports
from django.core.management.base import BaseCommand

from dashboard.sensor_config import get_config, get_sensors

logger = logging.getLogger("dashboard")


def find_serial_port():
    for port in serial.tools.list_ports.comports():
        dev = port.device.lower()
        if "usbmodem" in dev or "acm" in dev or "com" in dev:
            return port.device
    return None


def parse_sensor_line(line: str, prefix: str, key_map: dict):
    """Parseia linha genérica: PREFIX KEY1=val1,KEY2=val2,...
    Retorna dict {sensor_id: float_value} para chaves conhecidas."""
    if not line.startswith(prefix):
        return None
    try:
        data = line[len(prefix):]
        parts = dict(p.split("=", 1) for p in data.split(","))
        result = {}
        for raw_key, raw_val in parts.items():
            sensor_id = key_map.get(raw_key.strip().upper())
            if sensor_id is not None:
                result[sensor_id] = float(raw_val)
        return result if result else None
    except (ValueError, KeyError):
        return None


class Command(BaseCommand):
    help = "Ponte Serial ↔ Firebase — lê sensores LoRa e envia ao Firestore"

    def add_arguments(self, parser):
        parser.add_argument("--port", default=None, help="Porta serial (ex: COM3)")
        parser.add_argument("--baud", type=int, default=None, help="Baud rate")

    def handle(self, *args, **options):
        cfg = get_config()
        sensors = get_sensors()

        port = options["port"] or cfg.get("serial_port") or find_serial_port()
        if not port:
            self.stderr.write(self.style.ERROR(
                "Nenhuma porta serial encontrada. Configure em app_config.json "
                "ou passe --port COM3"
            ))
            sys.exit(1)

        baud = options["baud"] or cfg.get("baud_rate", 115200)
        prefix = cfg.get("data_prefix", "SENSOR_DATA:")

        # key_map: serial key (upper) → sensor id
        key_map = {s["key"].upper(): s["id"] for s in sensors}
        # doc_map: sensor id → firebase_doc name
        doc_map = {s["id"]: s["firebase_doc"] for s in sensors}

        self.stdout.write(self.style.SUCCESS(
            f"[Config] {len(sensors)} sensor(es) configurado(s): "
            + ", ".join(s["name"] for s in sensors)
        ))
        self.stdout.write(self.style.SUCCESS(f"[Serial] Conectando em {port} @ {baud}..."))

        import firebase_admin
        from firebase_admin import credentials, firestore

        if not firebase_admin._apps:
            cred_path = cfg.get("firebase_cred_path", "")
            if not cred_path:
                from django.conf import settings
                cred_path = settings.FIREBASE_CRED_PATH
            cred = credentials.Certificate(cred_path)
            firebase_admin.initialize_app(cred)

        db = firestore.client()
        self.stdout.write(self.style.SUCCESS("[Firebase] Inicializado com sucesso!"))

        try:
            ser = serial.Serial(port, baud, timeout=1)
        except serial.SerialException as e:
            self.stderr.write(self.style.ERROR(f"Erro ao abrir porta serial: {e}"))
            sys.exit(1)

        self.stdout.write(self.style.SUCCESS(
            f"[Serial] Escutando {port} — aguardando dados do receptor LoRa...\n"
        ))

        try:
            while True:
                raw = ser.readline()
                if not raw:
                    continue
                line = raw.decode("utf-8", errors="ignore").strip()
                if not line:
                    continue

                self.stdout.write(f"[RX] {line}")

                result = parse_sensor_line(line, prefix, key_map)
                if result:
                    self._upload(db, firestore, result, doc_map)
        except KeyboardInterrupt:
            self.stdout.write("\nEncerrado pelo usuário.")
        finally:
            ser.close()

    @staticmethod
    def _upload(db, firestore_module, values: dict, doc_map: dict):
        sensors_ref = db.collection("sensores")
        parts = []
        for sensor_id, value in values.items():
            doc_name = doc_map.get(sensor_id)
            if not doc_name:
                continue
            sensors_ref.document(doc_name).set({
                "valor": value,
                "timestamp": firestore_module.SERVER_TIMESTAMP,
            })
            sensors_ref.document(doc_name).collection("leituras").add({
                "valor": value,
                "timestamp": firestore_module.SERVER_TIMESTAMP,
            })
            parts.append(f"{sensor_id}={value}")
        logger.info("[Firebase] %s", ", ".join(parts))
