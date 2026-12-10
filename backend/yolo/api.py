"""API de reconocimiento y servidor de la interfaz para desarrollo local."""
from os import getenv
from pathlib import Path
import re
from threading import Lock
from time import monotonic
from uuid import UUID, uuid4

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

if __package__:
    from .clasificador import ImagenInvalida, analizar_frame
else:
    from clasificador import ImagenInvalida, analizar_frame

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
PRODUCCION = getenv("APP_ENV") == "production"
ORIGENES = []
for valor in getenv("ALLOWED_ORIGINS", "").split(","):
    origen = valor.strip()
    if origen:
        if not re.fullmatch(r"https://[a-z0-9.-]+(?::[1-9]\d{0,4})?", origen):
            raise ValueError("ALLOWED_ORIGINS requiere orígenes HTTPS exactos, sin rutas ni comodines")
        ORIGENES.append(re.compile(re.escape(origen) + r"\Z"))
if not PRODUCCION:
    ORIGENES.append(re.compile(r"http://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?\Z"))

app = Flask(__name__, static_folder=None if PRODUCCION else str(FRONTEND), static_url_path="")
app.config.update(MAX_CONTENT_LENGTH=8 * 1024 * 1024, LIMITAR_PREDICCIONES=PRODUCCION)
CORS(app, resources={r"^/api/.*$": {"origins": ORIGENES, "methods": ["GET", "POST", "OPTIONS"]}})
CONFIRMACIONES = 3
SESIONES = {}
SESIONES_LOCK = Lock()
TTL = 120
PREDICCION_LOCK = Lock()
INTERVALO_PREDICCION = 0.4
ultima_prediccion = -INTERVALO_PREDICCION


def index():
    return send_from_directory(FRONTEND, "index.html")


if not PRODUCCION:
    app.add_url_rule("/", view_func=index)


@app.before_request
def validar_origen():
    if request.method == "POST" and request.endpoint in {"reset", "predict"}:
        origen = request.headers.get("Origin")
        if origen and not any(permitido.fullmatch(origen) for permitido in ORIGENES):
            # El frontend local servido por el propio Flask también envía Origin.
            if PRODUCCION or origen != request.host_url.rstrip("/"):
                return jsonify(error="Origen no autorizado"), 403


@app.get("/api/health")
def health():
    return jsonify(ok=True, confirmaciones=CONFIRMACIONES)


@app.post("/api/reset")
def reset():
    ahora = monotonic()
    with SESIONES_LOCK:
        for sid in list(SESIONES):
            if ahora - SESIONES[sid]["tiempo"] > TTL and not SESIONES[sid]["lock"].locked():
                del SESIONES[sid]
        if len(SESIONES) >= 100:
            return jsonify(error="Demasiadas sesiones activas"), 503
        sid = str(uuid4())
        SESIONES[sid] = dict(tiempo=ahora, clase=None, consecutivas=0, lock=Lock())
    return jsonify(ok=True, sesion=sid)


@app.post("/api/predict")
def predict():
    global ultima_prediccion
    if not app.config["LIMITAR_PREDICCIONES"]:
        return procesar_prediccion()
    ocupado = (jsonify(error="Servidor ocupado; vuelve a intentar"), 429, {"Retry-After": "1"})
    if not PREDICCION_LOCK.acquire(blocking=False):
        return ocupado
    try:
        ahora = monotonic()
        if ahora - ultima_prediccion < INTERVALO_PREDICCION:
            return ocupado
        ultima_prediccion = ahora
        return procesar_prediccion()
    finally:
        PREDICCION_LOCK.release()


def procesar_prediccion():
    if request.mimetype != "multipart/form-data":
        return jsonify(error="Envía el frame y la sesión como multipart/form-data"), 400
    sid = request.form.get("sesion", "")
    try:
        UUID(sid)
    except ValueError:
        return jsonify(error="Inicia una sesión con /api/reset"), 400
    with SESIONES_LOCK:
        sesion = SESIONES.get(sid)
        if sesion is None or monotonic() - sesion["tiempo"] > TTL:
            return jsonify(error="Sesión vencida; reinicia la cámara"), 409
    archivo = request.files.get("frame")
    if archivo is None:
        with sesion["lock"]:
            sesion.update(clase=None, consecutivas=0)
        return jsonify(error="No se recibió frame"), 400
    with sesion["lock"]:
        if monotonic() - sesion["tiempo"] > 10:
            sesion.update(clase=None, consecutivas=0)
        try:
            resultado = analizar_frame(archivo)
        except ImagenInvalida as error:
            sesion.update(clase=None, consecutivas=0)
            return jsonify(error=str(error)), 400
        except Exception:
            sesion.update(clase=None, consecutivas=0)
            app.logger.exception("Falló la inferencia")
            return jsonify(error="No se pudo analizar la imagen; revisa el servidor"), 500
        clase = resultado["clase"]
        if clase is None:
            sesion.update(clase=None, consecutivas=0)
        else:
            cantidad = sesion["consecutivas"] + 1 if clase == sesion["clase"] else 1
            sesion.update(clase=clase, consecutivas=min(cantidad, CONFIRMACIONES))
        sesion["tiempo"] = monotonic()
        confirmada = sesion["consecutivas"] >= CONFIRMACIONES
        resultado.update(confirmada=confirmada, danza=clase if confirmada else None,
                         consecutivas=sesion["consecutivas"], requeridas=CONFIRMACIONES)
        if confirmada:
            resultado["estado"] = "confirmada"
        return jsonify(resultado)


@app.errorhandler(HTTPException)
def error_http(error):
    return jsonify(error=error.description), error.code


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
