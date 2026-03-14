"""
Serviço Firebase singleton — thread-safe.
Carrega credenciais uma vez e reutiliza a conexão Firestore.
Suporta sensores dinâmicos via app_config.json.
"""
import logging
import threading
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from django.conf import settings

from . import sensor_config

logger = logging.getLogger("dashboard")

LOCAL_TZ = ZoneInfo("America/Sao_Paulo")

_lock = threading.Lock()
_db = None


def _get_db():
    """Retorna cliente Firestore, inicializando na primeira chamada."""
    global _db
    if _db is not None:
        return _db

    with _lock:
        if _db is not None:
            return _db

        import firebase_admin
        from firebase_admin import credentials, firestore

        cred_path = sensor_config.get_config().get("firebase_cred_path") or settings.FIREBASE_CRED_PATH
        if not firebase_admin._apps:
            cred = credentials.Certificate(cred_path)
            firebase_admin.initialize_app(cred)

        _db = firestore.client()
        logger.info("Firebase Firestore inicializado com sucesso")
        return _db


def set_sensor_value(sensor_doc: str, valor: float) -> bool:
    """Grava valor atual e timestamp no documento do sensor, e adiciona leitura ao histórico."""
    db = _get_db()
    now = datetime.now(timezone.utc)

    # 1. Atualiza documento principal do sensor
    db.collection("sensores").document(sensor_doc).set(
        {"valor": valor, "timestamp": now}, merge=True
    )

    # 2. Adiciona leitura ao subcollection
    db.collection("sensores").document(sensor_doc).collection("leituras").add(
        {"valor": valor, "timestamp": now}
    )

    logger.info("Firebase: %s = %.4f", sensor_doc, valor)
    return True


def get_current_value(sensor_doc: str) -> dict:
    """Retorna valor atual e timestamp de um sensor."""
    db = _get_db()
    doc = db.collection("sensores").document(sensor_doc).get()
    if not doc.exists:
        return {"valor": None, "timestamp": None}

    data = doc.to_dict()
    ts = data.get("timestamp")
    if ts:
        ts = ts.astimezone(LOCAL_TZ).isoformat()

    return {"valor": data.get("valor"), "timestamp": ts}


def get_all_current() -> dict:
    """Retorna valores atuais de todos os sensores configurados."""
    sensors = sensor_config.get_sensors()
    result = {}
    for s in sensors:
        result[s["id"]] = get_current_value(s["firebase_doc"])
    return result


def get_readings(sensor_doc: str, hours: int = 24) -> list[dict]:
    """Retorna leituras históricas de um sensor."""
    from firebase_admin import firestore

    db = _get_db()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

    docs = (
        db.collection("sensores")
        .document(sensor_doc)
        .collection("leituras")
        .where(filter=firestore.FieldFilter("timestamp", ">=", cutoff))
        .order_by("timestamp")
        .stream()
    )

    readings = []
    for doc in docs:
        d = doc.to_dict()
        ts = d.get("timestamp")
        val = d.get("valor")
        if ts is not None and val is not None:
            ts_local = ts.astimezone(LOCAL_TZ)
            readings.append({
                "valor": float(val),
                "timestamp": ts_local.isoformat(),
            })

    return readings


def get_all_readings(hours: int = 24) -> dict:
    """Retorna leituras de todos os sensores configurados."""
    sensors = sensor_config.get_sensors()
    result = {}
    for s in sensors:
        result[s["id"]] = get_readings(s["firebase_doc"], hours)
    return result


def get_statistics(readings: list[dict]) -> dict:
    """Calcula estatísticas a partir de uma lista de leituras."""
    if not readings:
        return {"media": None, "minimo": None, "maximo": None, "desvio": None, "contagem": 0}

    valores = [r["valor"] for r in readings]
    n = len(valores)
    media = sum(valores) / n
    minimo = min(valores)
    maximo = max(valores)

    if n > 1:
        variancia = sum((v - media) ** 2 for v in valores) / (n - 1)
        desvio = variancia ** 0.5
    else:
        desvio = 0.0

    return {
        "media": round(media, 3),
        "minimo": round(minimo, 3),
        "maximo": round(maximo, 3),
        "desvio": round(desvio, 3),
        "contagem": n,
    }


def build_report(readings: list[dict], freq: str) -> list[dict]:
    """
    Agrupa leituras por período.
    freq: 'hour' ou 'day'
    """
    if not readings:
        return []

    from collections import defaultdict

    buckets = defaultdict(list)
    for r in readings:
        dt = datetime.fromisoformat(r["timestamp"])
        if freq == "hour":
            key = dt.strftime("%d/%m/%Y %H:00")
        else:
            key = dt.strftime("%d/%m/%Y")
        buckets[key].append(r["valor"])

    report = []
    for periodo, valores in sorted(buckets.items(), reverse=True):
        n = len(valores)
        media = sum(valores) / n
        report.append({
            "periodo": periodo,
            "media": round(media, 2),
            "minimo": round(min(valores), 2),
            "maximo": round(max(valores), 2),
            "leituras": n,
        })

    return report
