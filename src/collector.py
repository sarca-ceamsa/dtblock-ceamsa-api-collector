"""
API Collector — obtiene datos de la API MAVAL PPA Online y los guarda en MariaDB.
Expone una interfaz web en el puerto 7700 para configurar y monitorizar la recolección.
"""
import os
import json
import time
import logging
import threading
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from flask import Flask, jsonify, render_template, request

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("api-collector")

TZ = ZoneInfo("Europe/Madrid")

# ── Configuración (vars de entorno + overrides desde la web) ──────────────────
config = {
    "api_base_url":    os.getenv("API_BASE_URL",    "http://ppaonline-api.local/MAVAL.PPAONLINE.API").rstrip("/"),
    "api_num_steps":   os.getenv("API_NUM_STEPS",   "UnMinuto"),
    "tags_url":        os.getenv("TAGS_URL",         ""),
    "storage_api_url": os.getenv("STORAGE_API_URL",  "http://localhost:8090"),
    "scan_interval":   int(os.getenv("SCAN_INTERVAL",  "60")),
    "lookback_sec":    int(os.getenv("LOOKBACK_SEC",   "300")),
}
CONFIG_FILE   = "config.json"
TAGS_CACHE    = "tags_cache.json"

# ── Estado compartido (leído por la web) ─────────────────────────────────────
state = {
    "running":      True,
    "last_scan":    None,
    "last_rows":    0,
    "last_error":   None,
    "tags_loaded":  0,
    "log_tail":     [],   # últimas N líneas de log
}
state_lock = threading.Lock()

# ── Persistencia de config ────────────────────────────────────────────────────
def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                saved = json.load(f)
            config.update(saved)
            log.info("Configuración cargada desde disco")
        except Exception as e:
            log.warning(f"No se pudo cargar config: {e}")

def save_config():
    if os.path.dirname(CONFIG_FILE):
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)

# ── Envío a la Storage API ────────────────────────────────────────────────────
def post_to_api(rows: list) -> int:
    """Envía filas a POST /tags/bulk de la platgdia-ceamsa-api."""
    payload = [
        {
            "tag_name":    r[0],
            "value":       r[1],
            "status_code": r[2],
            "quality":     r[3],
            "timestamp":   r[4].isoformat() if hasattr(r[4], "isoformat") else str(r[4]),
        }
        for r in rows
    ]
    url = config["storage_api_url"].rstrip("/") + "/tags/bulk"
    r = requests.post(url, json=payload, timeout=120)
    r.raise_for_status()
    return r.json().get("inserted", len(rows))

# ── Tags ──────────────────────────────────────────────────────────────────────
def _save_tags_cache(tags):
    if os.path.dirname(TAGS_CACHE):
        os.makedirs(os.path.dirname(TAGS_CACHE), exist_ok=True)
    with open(TAGS_CACHE, "w") as f:
        json.dump(tags, f)

def _load_tags_cache():
    try:
        if os.path.exists(TAGS_CACHE):
            with open(TAGS_CACHE) as f:
                return json.load(f)
    except Exception:
        pass
    return None

def load_tags() -> dict:
    url = config["tags_url"]
    if url:
        try:
            r = requests.get(url, timeout=10)
            r.raise_for_status()
            tags = r.json()
            _save_tags_cache(tags)
            return tags
        except Exception as e:
            log.warning(f"No se pudo cargar tags desde URL: {e}")
    cached = _load_tags_cache()
    return cached or {}

# ── Llamada a la API ──────────────────────────────────────────────────────────
def _fmt_ts(dt: datetime) -> str:
    """Formatea datetime con offset: 2024-01-16T19:20:30.000+01:00"""
    s = dt.strftime("%Y-%m-%dT%H:%M:%S.000%z")
    return s[:-2] + ":" + s[-2:]   # +0200 → +02:00

def fetch_api(tag_paths: list, since: datetime, until: datetime) -> list:
    """POST a GetChartData. Usa params dict para que requests URL-encode el '+' del offset."""
    url    = f"{config['api_base_url']}/api/PPAOnline/GetChartData"
    params = {
        "FechaInicioUTC": _fmt_ts(since),
        "FechaFinalUTC":  _fmt_ts(until),
        "NumSteps":       config["api_num_steps"],
    }
    try:
        r = requests.post(
            url, params=params, json=tag_paths,
            headers={"accept": "*/*", "Content-Type": "application/json"},
            timeout=300,
        )
        r.raise_for_status()
        return r.json()
    except requests.HTTPError as e:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}") from e
    except Exception as e:
        raise RuntimeError(str(e)) from e

def parse_response(api_response: list, tags: dict) -> list:
    """
    Formato real de la API (array plano, un objeto por punto):
    [
      {
        "TagName": "L3_PRIMERAEXTRACCION...PEX_P2M_I_CAUDALFT385",
        "TagDescription": "...",
        "x": "2026-06-01T09:16:00Z",   <- timestamp UTC
        "y": "18867.5",                 <- valor como string
        "MinY": null, "MaxY": null, "AlarmY": null
      },
      ...
    ]
    """
    path_to_name = {v.replace("ns=2;s=", ""): k for k, v in tags.items()}
    rows = []
    for pt in api_response:
        tag_path = pt.get("TagName") or pt.get("tagName") or ""
        db_key   = path_to_name.get(tag_path, tag_path.split(".")[-1])

        raw_val = pt.get("y")
        raw_ts  = pt.get("x")

        try:
            value = float(raw_val) if raw_val is not None else None
        except (TypeError, ValueError):
            value = None

        try:
            ts = datetime.fromisoformat(str(raw_ts).replace("Z", "+00:00"))
            ts_local = ts.astimezone(TZ).replace(tzinfo=None)
        except Exception:
            ts_local = datetime.now()

        rows.append((db_key, value, 0, "Good", ts_local))
    return rows

def insert_rows(rows: list) -> int:
    if not rows:
        return 0
    return post_to_api(rows)

# ── Log circular (para la web) ────────────────────────────────────────────────
def _log(msg: str, level="INFO"):
    ts = datetime.now(tz=TZ).strftime("%H:%M:%S")
    entry = {"ts": ts, "level": level, "msg": msg}
    with state_lock:
        state["log_tail"].append(entry)
        if len(state["log_tail"]) > 100:
            state["log_tail"].pop(0)
    if level == "ERROR":
        log.error(msg)
    elif level == "WARN":
        log.warning(msg)
    else:
        log.info(msg)

# ── Ciclo de recolección ──────────────────────────────────────────────────────
_last_scan: datetime | None = None

def run_cycle(since: datetime | None = None, until: datetime | None = None):
    """Ejecuta un ciclo de recolección. Si se pasan since/until se usa ese rango."""
    global _last_scan
    tags = load_tags()
    if not tags:
        _log("Sin tags configurados", "WARN")
        with state_lock:
            state["tags_loaded"] = 0
        return

    with state_lock:
        state["tags_loaded"] = len(tags)

    tag_paths = [v.replace("ns=2;s=", "") for v in tags.values()]
    now   = datetime.now(tz=TZ)
    _since = since or (_last_scan if _last_scan else now - timedelta(seconds=config["lookback_sec"]))
    _until = until or now

    _log(f"Consultando API: {_since.strftime('%d/%m %H:%M:%S')} → {_until.strftime('%d/%m %H:%M:%S')} | {len(tag_paths)} tags | steps={config['api_num_steps']}")

    try:
        api_data = fetch_api(tag_paths, _since, _until)
    except RuntimeError as e:
        _log(f"Error API: {e}", "ERROR")
        with state_lock:
            state["last_error"] = str(e)
        return

    # Log de la respuesta raw para depuración del formato
    if api_data:
        preview = json.dumps(api_data, ensure_ascii=False)[:600]
        _log(f"Respuesta API (muestra): {preview}")
    else:
        _log("API devolvió respuesta vacía o null", "WARN")

    rows = parse_response(api_data, tags) if api_data else []
    if not rows:
        _log("Sin filas parseables — revisa el formato de la respuesta arriba", "WARN")
    else:
        try:
            n = insert_rows(rows)
            _log(f"Insertadas {n} filas en opcua_data")
            with state_lock:
                state["last_rows"]  = n
                state["last_error"] = None
        except Exception as e:
            _log(f"Error BD: {e}", "ERROR")
            with state_lock:
                state["last_error"] = str(e)

    if until is None:   # solo actualizar last_scan en ciclos automáticos
        _last_scan = now
    with state_lock:
        state["last_scan"] = now.strftime("%d/%m/%Y %H:%M:%S")

def collector_loop():
    _log("Colector iniciado")
    while True:
        if state["running"]:
            try:
                run_cycle()
            except Exception as e:
                _log(f"Error inesperado: {e}", "ERROR")
        time.sleep(config["scan_interval"])

# ── Flask app ─────────────────────────────────────────────────────────────────
app = Flask(__name__)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/status")
def api_status():
    with state_lock:
        return jsonify({**state, "config": {k: v for k, v in config.items() if k != "db_password"}})

@app.route("/api/config", methods=["POST"])
def api_config():
    data = request.json or {}
    for k in ("api_base_url", "api_num_steps", "tags_url", "storage_api_url", "scan_interval", "lookback_sec"):
        if k in data:
            config[k] = int(data[k]) if k in ("scan_interval", "lookback_sec") else data[k]
    save_config()
    _log("Configuración actualizada")
    return jsonify({"ok": True})

@app.route("/api/run-now", methods=["POST"])
def api_run_now():
    """Ciclo inmediato (sin rango de fechas, usa last_scan → ahora)."""
    threading.Thread(target=run_cycle, daemon=True).start()
    return jsonify({"ok": True})

@app.route("/api/get-history", methods=["POST"])
def api_get_history():
    """Devuelve histórico directo de la API MAVAL para el simulador."""
    data = request.json or {}
    tags_req = data.get("tags", [])
    since_str = data.get("since")
    until_str = data.get("until")
    
    tags_dict = load_tags()
    tag_paths = []
    for t in tags_req:
        if t in tags_dict:
            tag_paths.append(tags_dict[t].replace("ns=2;s=", ""))
        else:
            # Si el usuario pasa directamente el ID OPC UA (por si acaso)
            tag_paths.append(t.replace("ns=2;s=", ""))

    if not tag_paths:
        return jsonify([])

    try:
        since = datetime.fromisoformat(since_str).replace(tzinfo=TZ) if since_str else datetime.now(tz=TZ) - timedelta(days=30)
        until = datetime.fromisoformat(until_str).replace(tzinfo=TZ) if until_str else datetime.now(tz=TZ)
    except Exception as e:
        return jsonify({"error": f"Fecha inválida: {e}"}), 400
    
    try:
        _log(f"Simulador solicitó histórico: {since.strftime('%d/%m')} -> {until.strftime('%d/%m')} para {len(tag_paths)} tags")
        api_data = fetch_api(tag_paths, since, until)
        rows = parse_response(api_data, tags_dict)
        # rows format: (db_key, value, status, quality, ts_local)
        result = [
            {"node_id": r[0], "value": r[1], "timestamp": r[4].isoformat()}
            for r in rows
        ]
        return jsonify(result)
    except Exception as e:
        _log(f"Error en get-history: {e}", "ERROR")
        return jsonify({"error": str(e)}), 500

@app.route("/api/import", methods=["POST"])
def api_import():
    """Importación histórica para un rango de fechas concreto."""
    data   = request.json or {}
    since_str = data.get("since")
    until_str = data.get("until")
    try:
        since = datetime.fromisoformat(since_str).replace(tzinfo=TZ) if since_str else None
        until = datetime.fromisoformat(until_str).replace(tzinfo=TZ) if until_str else None
    except Exception as e:
        return jsonify({"error": f"Fecha inválida: {e}"}), 400
    threading.Thread(target=run_cycle, args=(since, until), daemon=True).start()
    return jsonify({"ok": True})

@app.route("/api/toggle", methods=["POST"])
def api_toggle():
    with state_lock:
        state["running"] = not state["running"]
        return jsonify({"running": state["running"]})

if __name__ == "__main__":
    os.makedirs("/app/data", exist_ok=True)
    load_config()
    threading.Thread(target=collector_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=7700, debug=False)
