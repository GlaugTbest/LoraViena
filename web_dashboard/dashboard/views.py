import json
import logging

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import firebase_service as fb
from . import sensor_config

logger = logging.getLogger("dashboard")

# Token compartilhado com o Pico W (troque em produção)
PICO_AUTH_TOKEN = "pico-lora-2024-secret"


@login_required
@require_GET
def index(request):
    """Página principal do dashboard."""
    return render(request, "dashboard/index.html")


@login_required
@require_GET
def relatorios(request):
    """Página de relatórios."""
    return render(request, "dashboard/relatorios.html")


# ──────────────────────────────────────────────
# API JSON (consumida via fetch pelo frontend)
# ──────────────────────────────────────────────

@login_required
@require_GET
def api_config(request):
    """Retorna configuração dos sensores para o frontend."""
    sensors = sensor_config.get_sensors()
    safe_sensors = []
    for s in sensors:
        safe_sensors.append({
            "id": s.get("id", ""),
            "name": s.get("name", ""),
            "unit": s.get("unit", ""),
            "color": s.get("color", "#ffffff"),
            "icon": s.get("icon", "📊"),
            "min_ideal": s.get("min_ideal", 0),
            "max_ideal": s.get("max_ideal", 100),
            "min_warning": s.get("min_warning", 0),
            "max_warning": s.get("max_warning", 100),
        })
    return JsonResponse({"sensors": safe_sensors})


@login_required
@require_GET
def api_current(request):
    """Retorna valores atuais de todos os sensores configurados."""
    try:
        data = fb.get_all_current()
        return JsonResponse({"sensors": data})
    except Exception:
        logger.exception("Erro ao buscar valores atuais")
        return JsonResponse({"error": "Erro ao buscar dados"}, status=500)


@login_required
@require_GET
def api_readings(request):
    """Retorna leituras históricas de todos os sensores. Query param: hours."""
    try:
        hours = int(request.GET.get("hours", 24))
        hours = max(1, min(hours, 720))

        data = fb.get_all_readings(hours)
        return JsonResponse({"sensors": data})
    except Exception:
        logger.exception("Erro ao buscar leituras")
        return JsonResponse({"error": "Erro ao buscar leituras"}, status=500)


@login_required
@require_GET
def api_stats(request):
    """Retorna estatísticas de todos os sensores. Query param: hours."""
    try:
        hours = int(request.GET.get("hours", 24))
        hours = max(1, min(hours, 720))

        all_readings = fb.get_all_readings(hours)
        result = {}
        for sensor_id, readings in all_readings.items():
            result[sensor_id] = fb.get_statistics(readings)
        return JsonResponse({"sensors": result})
    except Exception:
        logger.exception("Erro ao calcular estatísticas")
        return JsonResponse({"error": "Erro ao calcular estatísticas"}, status=500)


@login_required
@require_GET
def api_report(request):
    """
    Retorna relatório agrupado de todos os sensores.
    Query params: hours (default 24), freq ('hour' ou 'day')
    """
    try:
        hours = int(request.GET.get("hours", 24))
        hours = max(1, min(hours, 720))
        freq = request.GET.get("freq", "hour")
        if freq not in ("hour", "day"):
            freq = "hour"

        all_readings = fb.get_all_readings(hours)
        result = {}
        for sensor_id, readings in all_readings.items():
            result[sensor_id] = fb.build_report(readings, freq)
        return JsonResponse({"sensors": result})
    except Exception:
        logger.exception("Erro ao gerar relatório")
        return JsonResponse({"error": "Erro ao gerar relatório"}, status=500)


# ──────────────────────────────────────────────
# API de Ingestão (Pico W → Django → Firestore)
# ──────────────────────────────────────────────

@csrf_exempt
@require_POST
def api_ingest(request):
    """Recebe dados de sensores do Pico W via HTTP POST.

    Espera JSON: {"token": "...", "ph": 7.1, "temp": 25.3}
    Grava no Firestore via firebase_service.
    """
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({"error": "JSON invalido"}, status=400)

    # Autenticação simples por token
    if data.get("token") != PICO_AUTH_TOKEN:
        return JsonResponse({"error": "Token invalido"}, status=403)

    sensors = sensor_config.get_sensors()
    results = {}
    for s in sensors:
        key = s["key"].lower()  # "PH" -> "ph", "TEMP" -> "temp"
        valor = data.get(key)
        if valor is not None:
            try:
                fb.set_sensor_value(s["firebase_doc"], float(valor))
                results[s["id"]] = "ok"
            except Exception:
                logger.exception("Erro ao gravar sensor %s", s["id"])
                results[s["id"]] = "erro"

    if not results:
        return JsonResponse({"error": "Nenhum sensor encontrado no payload"}, status=400)

    return JsonResponse({"status": "ok", "sensors": results})
