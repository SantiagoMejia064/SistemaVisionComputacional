"""Verifica los pesos de la entrega y baja los checkpoints ausentes en el build."""
from hashlib import file_digest
from os import getenv, link, name, rename
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener


RAIZ = Path(__file__).resolve().parents[1]
MODELOS = (
    ("yolo11n-pose.pt", None, 6_255_593,
     "869e83fcdffdc7371fa4e34cd8e51c838cc729571d1635e5141e3075e9319dc0"),
    ("models/cnn/cnn_filtro_pose.pth", "CNN_MODEL_URL", 9_800_663,
     "149594ea17a5189caaeaa78c81e7d01c4bb3a65ad35a67cedd1fa33bc5c810da"),
    ("models/yolo/pose_classifier.pth", "MLP_MODEL_URL", 21_109,
     "56cf5a07505f49715adece040d90e7ffa2fb62ca10596c284532f6ba9ee83df6"),
)


class RedireccionHTTPS(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("Redirección sin HTTPS")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def verificar(ruta, tamano, sha256):
    if ruta.stat().st_size == tamano:
        with ruta.open("rb") as archivo:
            if file_digest(archivo, "sha256").hexdigest() == sha256:
                return
    raise SystemExit(f"{ruta.name}: el tamaño o SHA-256 no coincide con la entrega")


def preparar(ruta_relativa, variable, tamano, sha256):
    ruta = RAIZ / ruta_relativa
    if not ruta.exists():
        if not variable:
            raise SystemExit(f"Falta {ruta_relativa}, que debe estar versionado en Git")
        url = getenv(variable, "").strip()
        try:
            destino = urlsplit(url)
            if destino.scheme != "https" or not destino.hostname or destino.username is not None:
                raise ValueError("Se requiere una descarga directa por HTTPS")
            ruta.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=ruta.parent) as temporal:
                copia = Path(temporal) / ruta.name
                conexion = build_opener(RedireccionHTTPS())
                with conexion.open(url, timeout=30) as respuesta, copia.open("wb") as archivo:
                    # Un byte extra permite detectar una respuesta más grande que el peso esperado.
                    restante = tamano + 1
                    while restante and (bloque := respuesta.read(min(restante, 64 * 1024))):
                        archivo.write(bloque)
                        restante -= len(bloque)
                verificar(copia, tamano, sha256)
                try:
                    # En Windows rename falla si el destino ya existe.
                    if name == "nt":
                        rename(copia, ruta)
                    else:
                        link(copia, ruta)
                except FileExistsError:
                    pass  # Otra ejecución publicó el archivo. Se verifica igualmente.
        except (OSError, ValueError) as error:
            # La URL puede estar firmada; nunca se incluye en los logs.
            raise SystemExit(f"{ruta_relativa}: revisa la descarga HTTPS en {variable} ({type(error).__name__})") from None
    verificar(ruta, tamano, sha256)
    print(f"Verificado {ruta_relativa}")


if __name__ == "__main__":
    for modelo in MODELOS:
        preparar(*modelo)
