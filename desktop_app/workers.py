"""Workers em background para comunicação serial e Firebase."""
import queue
import threading

from PySide6.QtCore import QThread, Signal

import serial
import serial.tools.list_ports


def list_serial_ports():
    """Retorna lista de portas seriais disponíveis."""
    return [p.device for p in serial.tools.list_ports.comports()]


class SerialWorker(QThread):
    """Lê a porta serial em background e emite dados parseados."""

    data_received = Signal(dict)
    raw_line = Signal(str)
    connected = Signal()
    disconnected = Signal()
    error = Signal(str)

    def __init__(self, port: str, baud: int, prefix: str = "SENSOR_DATA:"):
        super().__init__()
        self.port = port
        self.baud = baud
        self.prefix = prefix
        self._running = False

    def run(self):
        self._running = True
        try:
            ser = serial.Serial(self.port, self.baud, timeout=1)
        except Exception as e:
            self.error.emit(f"Erro ao abrir {self.port}: {e}")
            return

        self.connected.emit()
        try:
            while self._running:
                raw = ser.readline()
                if not raw:
                    continue
                line = raw.decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                self.raw_line.emit(line)

                if line.startswith(self.prefix):
                    data_str = line[len(self.prefix):]
                    try:
                        values = {}
                        for p in data_str.split(","):
                            k, v = p.split("=", 1)
                            values[k.strip()] = float(v.strip())
                        if values:
                            self.data_received.emit(values)
                    except (ValueError, IndexError):
                        pass
        except Exception as e:
            if self._running:
                self.error.emit(str(e))
        finally:
            try:
                ser.close()
            except Exception:
                pass
            self.disconnected.emit()

    def stop(self):
        self._running = False
        self.wait(3000)


class FirebaseClient:
    """Gerencia conexão Firebase e uploads assíncronos."""

    def __init__(self):
        self.db = None
        self._upload_queue = queue.Queue()
        self._thread = None
        self._running = False
        self.initialized = False

    def initialize(self, cred_path: str):
        import firebase_admin
        from firebase_admin import credentials, firestore

        if firebase_admin._apps:
            self.db = firestore.client()
        else:
            cred = credentials.Certificate(cred_path)
            firebase_admin.initialize_app(cred)
            self.db = firestore.client()

        self.initialized = True
        self._running = True
        self._thread = threading.Thread(target=self._upload_loop, daemon=True)
        self._thread.start()

    def _upload_loop(self):
        from firebase_admin import firestore as fs

        while self._running:
            try:
                task = self._upload_queue.get(timeout=1)
            except queue.Empty:
                continue

            sensor_doc, value = task
            try:
                ref = self.db.collection("sensores").document(sensor_doc)
                ref.set({"valor": value, "timestamp": fs.SERVER_TIMESTAMP})
                ref.collection("leituras").add(
                    {"valor": value, "timestamp": fs.SERVER_TIMESTAMP}
                )
            except Exception as e:
                print(f"[Firebase] Erro upload: {e}")

    def upload(self, sensor_doc: str, value: float):
        if self.initialized:
            self._upload_queue.put((sensor_doc, value))

    def get_history(self, sensor_doc: str, hours: int = 24):
        from firebase_admin import firestore as fs
        from datetime import datetime, timedelta, timezone

        if not self.initialized:
            return []

        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        docs = (
            self.db.collection("sensores")
            .document(sensor_doc)
            .collection("leituras")
            .where(filter=fs.FieldFilter("timestamp", ">=", cutoff))
            .order_by("timestamp")
            .stream()
        )
        data = []
        for doc in docs:
            d = doc.to_dict()
            ts = d.get("timestamp")
            val = d.get("valor")
            if ts is not None and val is not None:
                data.append((ts.timestamp(), float(val)))
        return data

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)


class HistoryWorker(QThread):
    """Carrega dados históricos do Firebase em background."""

    finished = Signal(str, list)
    error = Signal(str)

    def __init__(self, firebase_client: FirebaseClient, sensor_doc: str,
                 sensor_key: str, hours: int):
        super().__init__()
        self.firebase_client = firebase_client
        self.sensor_doc = sensor_doc
        self.sensor_key = sensor_key
        self.hours = hours

    def run(self):
        try:
            data = self.firebase_client.get_history(self.sensor_doc, self.hours)
            self.finished.emit(self.sensor_key, data)
        except Exception as e:
            self.error.emit(str(e))
