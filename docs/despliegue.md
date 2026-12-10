# Despliegue de Colombia en Movimiento

La rama `despliegue` prepara un sitio estático en Vercel y una API Flask en Render. Vercel incorpora el origen HTTPS público de Render al construir `frontend/dist`. El navegador envía las capturas JPEG directamente a Render y Render autoriza por CORS los orígenes configurados.

## Desarrollo local

Usa Python 3.12 y las dependencias de `requirements.txt`. Coloca los tres pesos según las instrucciones del README. [Instalación local](../README.md#14-instalación-y-ejecución-local)

Ejecuta este comando desde la raíz en PowerShell.

```powershell
.\.venv\Scripts\python.exe -m backend.yolo.api
```

Abre `http://127.0.0.1:5000`. También puedes usar Live Server desde `localhost` y dejar Flask en el puerto `5000`. Flask sirve la página y la API en local. El sitio público necesita HTTPS para que el navegador habilite la cámara.

## Preparar los pesos y la rama

| Archivo | Tamaño | Origen para el build de Render |
| --- | ---: | --- |
| `yolo11n-pose.pt` | 5,97 MiB | Archivo versionado en Git |
| `models/cnn/cnn_filtro_pose.pth` | 9,35 MiB | Descarga desde `CNN_MODEL_URL` |
| `models/yolo/pose_classifier.pth` | 20,61 KiB | Descarga desde `MLP_MODEL_URL` |

Los dos `.pth` caben en Git normal. GitHub avisa a partir de 50 MiB por archivo y bloquea archivos de más de 100 MiB. Se mantienen las reglas de exclusión para evitar incorporar modelos al historial. Git LFS añadiría almacenamiento y transferencia a la entrega; la descarga HTTPS deja los pesos fuera del repositorio y del frontend. [Límites de GitHub](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)

1. Coloca una copia de cada `.pth` en almacenamiento bajo tu control, con permiso para distribuirlo. Puedes usar activos de un GitHub Release si los pesos se pueden publicar, o enlaces firmados desde almacenamiento privado. Usa enlaces HTTPS que entreguen el binario directamente, sin inicio de sesión ni página intermedia. Conserva los enlaces firmados en Render y comprueba que sigan vigentes para cada build.
2. Ejecuta `.\.venv\Scripts\python.exe backend/preparar_modelos.py` para verificar el tamaño y SHA-256 de los tres archivos locales. En un clon limpio, el script toma las dos URL del entorno, valida cada descarga en un archivo temporal y la coloca en su ruta cuando coincide. Los archivos ya presentes se verifican en su sitio.
3. Revisa los cambios, crea el commit y, cuando decidas publicar la configuración, sube `despliegue` a GitHub. La rama remota debe contener ese commit para que Render y Vercel lo lean.

## Crear y conectar los servicios

1. En Render, crea un **Blueprint** desde el repositorio y elige `despliegue` y el `render.yaml` de la raíz. Completa `CNN_MODEL_URL` y `MLP_MODEL_URL`. Render define `PORT` y ejecuta Gunicorn en `0.0.0.0:$PORT` con un worker y cuatro hilos. La primera comprobación puede hacerse con `/api/health` desde la URL de Render cuando el servicio esté listo. Debe devolver `{"ok":true,"confirmaciones":3}`. Puedes agregar `ALLOWED_ORIGINS` después. [Configuración de Blueprint](https://render.com/docs/blueprint-spec) · [Puerto del servicio](https://render.com/docs/web-services#port-binding)
2. En Vercel, importa el mismo repositorio y configura **Root Directory** como `frontend`. Selecciona la rama `despliegue` para la publicación de producción si Vercel elige otra. El `vercel.json` fija el preset **Other**, el comando `node build.mjs` y la salida `dist`. En **Environment Variables**, define `API_BASE_URL` con el origen público HTTPS de Render y ejecuta el build de esa rama. Si la primera importación quedó como Preview, verifica la rama de producción y publica el commit de `despliegue` como Production. [Configuración del build](https://vercel.com/docs/builds/configure-a-build)
3. En Render, añade `ALLOWED_ORIGINS` con el origen HTTPS exacto de Vercel. Para varios dominios, escribe una lista separada por comas. Usa solo esquema, host y puerto si corresponde. Las URLs de Preview requieren su propio origen exacto. Guarda el cambio y reinicia o vuelve a desplegar según la opción del panel.
4. Abre la URL de Vercel, permite la cámara y prueba activar, cambiar de dispositivo y apagar. Con una postura conocida, comprueba los 17 puntos, el filtro CNN, tres predicciones consecutivas y la ficha cultural con video.

| Variable | Dónde | Valor |
| --- | --- | --- |
| `CNN_MODEL_URL`, `MLP_MODEL_URL` | Render | Enlaces de descarga directa HTTPS para los dos `.pth` |
| `API_BASE_URL` | Vercel | Origen HTTPS público de la API. Queda visible en el HTML generado |
| `ALLOWED_ORIGINS` | Render | Orígenes de Vercel autorizados. Vacío deja la API sin orígenes web autorizados |
| `APP_ENV` | Render, ya definido | `production` activa el perfil de API pública |
| `OMP_NUM_THREADS`, `MKL_NUM_THREADS` | Render, ya definidos | Un hilo para operaciones de CPU en PyTorch |
| `YOLO_AUTOINSTALL` | Render, ya definido | `false` evita instalar paquetes durante la ejecución |
| `PORT` | Render, automático | Puerto en el que escucha Gunicorn |

`.env.example` enumera los valores que se gestionan en los paneles. Para cambiar la URL del backend, actualiza `API_BASE_URL` y vuelve a construir Vercel.

## Contrato HTTP y diagnóstico

| Ruta | Solicitud y resultado |
| --- | --- |
| `GET /api/health` | Devuelve `ok` y `confirmaciones`. La aplicación queda disponible cuando termina la carga inicial de los modelos |
| `POST /api/reset` | Crea un UUID de sesión y devuelve `ok` y `sesion`. El límite es de 100 sesiones activas |
| `POST /api/predict` | Recibe `sesion` y `frame` en `multipart/form-data`. Devuelve el estado de reconocimiento, puntos y contadores. El cuerpo admite hasta 8 MiB y la imagen hasta 16 megapíxeles |

- **Fallo en el build de Render.** Un error de descarga o SHA-256 suele indicar un enlace caducado, una página HTML o un checkpoint distinto. Verifica el archivo original. Si falla la instalación, comprueba que se use Python 3.12 y `requirements-render.txt`. Las ruedas de Torch y Torchvision son para Linux x86_64 y CPU. Ultralytics headless mantiene la versión local y usa OpenCV sin bibliotecas gráficas. [Torch CPU](https://download.pytorch.org/whl/cpu/torch/) · [Torchvision CPU](https://download.pytorch.org/whl/cpu/torchvision/) · [Ultralytics headless](https://pypi.org/project/ultralytics-opencv-headless/8.4.208/)
- **La cámara abre, pero la API no responde.** Prueba `/api/health` en el dominio de Render. Si responde, revisa en la pestaña de red del navegador la URL real de `/api/reset` y que `ALLOWED_ORIGINS` contenga el origen exacto de la página. Un `403` indica un origen rechazado. La configuración estática usa `API_BASE_URL` en tiempo de build.
- **Espera agotada.** La interfaz admite hasta 75 segundos para abrir sesión y 30 para una predicción. Si el navegador pierde la conexión, recibe una respuesta de infraestructura o agota la espera, muestra el estado correspondiente. Mira los logs de Render para identificar la causa y reactiva la cámara cuando `/api/health` responda.
- **Servidor ocupado o sesión vencida.** La API acepta una predicción simultánea y separa los inicios al menos 400 ms. Cuando recibe un `429`, la interfaz reintenta al cabo de un segundo. Una sesión se vence tras dos minutos de inactividad, pierde la racha después de una pausa de más de diez segundos y desaparece si el worker se reinicia. Ante un `409`, reactiva la cámara. Mantén una sola instancia y un worker mientras las sesiones estén en memoria.

## Rendimiento y medios

Medición local por HTTP en Windows con Python 3.12.14, Torch 2.15.0 CPU y un hilo. Se midió el proceso Flask con los pesos reales y el perfil de API de producción. Cada serie usó 12 solicitudes después del primer fotograma. El video usado para el segundo caso produjo 17 puntos y pasó por la CNN, aunque el MLP no llegó a ejecutarse por falta de puntos visibles con suficiente confianza.

| Caso | Tamaño JPEG | Mediana HTTP | Percentil 95 |
| --- | ---: | ---: | ---: |
| Fotograma negro de 640 × 480 | 5,3 KiB | 128 ms | 156 ms |
| Fotograma de bambuco de 1280 × 720 | 45,2 KiB | 200 ms | 226 ms |

La importación de Flask y los modelos tomó 6,9 s. El proceso usó 342 MiB al cargar, 407 MiB después del primer fotograma y alcanzó 499 MiB de pico durante la prueba. Ante cuatro predicciones simultáneas, una respondió `200` y tres recibieron `429`. La cámara envía una solicitud a la vez, usa JPEG al 85 % con ancho máximo de 1280 píxeles y espera 400 ms tras la respuesta. El máximo teórico es 2,5 fotogramas por segundo; a 200 ms de latencia efectiva son aproximadamente 1,7.

**La viabilidad de Render Free sigue pendiente.** Ofrece 512 MB de RAM y 0,1 CPU, suspende el servicio después de 15 minutos sin tráfico y la reactivación suele tomar alrededor de un minuto. El pico local deja poco margen para Gunicorn, el entorno Linux y otros tamaños de imagen. Comprueba memoria, latencia y reinicios antes de usarlo en una demostración pública. Si aparecen reinicios por memoria o latencias que interrumpen la racha, evalúa una instancia con más memoria y CPU. [Planes y capacidad](https://render.com/docs/blueprint-spec) · [Suspensión y reactivación](https://render.com/docs/free)

Los cuatro videos son MP4 de 1920 × 1080 y duran alrededor de 30 segundos cada uno. Suman 145,83 MiB y el frontend completo ocupa aproximadamente 147 MiB. Se sirven con sus rutas relativas desde Vercel. Usa la integración con GitHub, dado que el envío de fuentes mediante la CLI de Vercel Hobby tiene un límite de 100 MB. Para reducir el ancho de banda más adelante, se pueden exportar versiones web de menor resolución y conservar los originales. [Límites de Vercel](https://vercel.com/docs/limits#static-file-uploads)

## Repetir las comprobaciones locales

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
node --test frontend/js/deteccion.test.cjs
.\.venv\Scripts\python.exe backend/preparar_modelos.py
```

Para validar la salida estática, define `API_BASE_URL` en la terminal y ejecuta `node frontend/build.mjs` desde la raíz. El build falla si el origen está ausente o no es HTTPS. La página generada queda en `frontend/dist/index.html` junto a los mismos recursos que usa Flask.
