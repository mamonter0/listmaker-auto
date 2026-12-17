import os

# URL del foro a scrapear. Se inyecta vía secret/env-var FORUM_BASE_URL para no
# acoplar el código a un foro concreto y no exponer el target en el repo público.
BASE_URL = os.environ.get("FORUM_BASE_URL", "").strip()
if not BASE_URL:
    raise RuntimeError(
        "FORUM_BASE_URL no está definida. Configúrala como secret en GitHub "
        "Actions (Settings → Secrets → Actions) o como variable de entorno local."
    )
if not BASE_URL.endswith("/"):
    BASE_URL += "/"

LIST_DIR = "lists"
COOKIES_FILE = os.path.join(LIST_DIR, "session.cookies")
ARTISTS_FILE = os.path.join(LIST_DIR, "artists.txt")
HISTORY_FILE = os.path.join(LIST_DIR, "history.json")
DELTA_FILE = os.path.join(LIST_DIR, "deltas.txt")
DELTA_JSONL_FILE = os.path.join(LIST_DIR, "deltas.jsonl")
OUTPUT_FILE = os.path.join(LIST_DIR, "final_list.txt")
FAILED_FILE = os.path.join(LIST_DIR, "failed_artists.json")
# Runs seguidos que lleva fallando cada perfil ({url: {count, reason, since}}).
FAIL_STREAKS_FILE = os.path.join(LIST_DIR, "failure_streaks.json")
ARTISTS_INDEX_FILE = os.path.join(LIST_DIR, "artists_index.json")
SEEN_REMOVALS_FILE = os.path.join(LIST_DIR, "seen_removals.json")
PENDING_CHAPTERS_FILE = os.path.join(LIST_DIR, "pending_chapters.json")
# Intentos fallidos por capítulo ({"autor|hilo|capitulo": n}) y capítulos dados
# por perdidos. Un capítulo cuyo PDF no sale en MAX_CHAPTER_ATTEMPTS runs
# distintos deja de reintentarse y pasa a lost_chapters.json.
PENDING_ATTEMPTS_FILE = os.path.join(LIST_DIR, "pending_attempts.json")
LOST_CHAPTERS_FILE = os.path.join(LIST_DIR, "lost_chapters.json")
MAX_CHAPTER_ATTEMPTS = 5
# Autorreparación (scripts/reconcile.py): capítulos que salieron en algún delta
# y no tienen PDF en Drive vuelven a pending. Si de golpe faltan más de
# RECONCILE_MAX no se reencola nada: sería un fallo al listar Drive, no huecos
# reales, y reencolarlos martillearía el foro.
RECONCILE_STATUS_FILE = os.path.join(LIST_DIR, "reconcile_status.json")
RECONCILE_MAX = 25
# PDFs que han llegado a Drive ({"autor|hilo|título": id}). Sirve para distinguir
# un capítulo que nunca se subió (se reencola) de uno borrado a mano (no).
DRIVE_SEEN_FILE = os.path.join(LIST_DIR, "drive_seen.json")
# El writer para a los WRITER_STOP_MINUTES de empezar el job y deja el resto en
# pending. GitHub lo mata a los 330 sin dejar subir nada; el margen es para la
# subida (~1,5 s por PDF) y para una espera larga por rate limit.
WRITER_STOP_MINUTES = 255
# Tiempo máximo de carga de una página. Tiene que quedar por debajo de los
# 120 s del cliente HTTP de Selenium: si no, un Chrome colgado salta como
# ReadTimeoutError (no es WebDriverException) y tumba el run entero.
PAGE_LOAD_TIMEOUT = 100
# Fotos de los PDFs (src/shrink.py). Un PDF de más de PDF_SHRINK_OVER_MB se
# recomprime con el primer ajuste (ppp, calidad JPEG); si sigue por encima de
# PDF_MAX_MB, con el siguiente; y si ni así baja, se guarda sin fotos.
PDF_SHRINK_OVER_MB = 1
PDF_MAX_MB = 10
PDF_SHRINK_STEPS = [(250, 80), (150, 70)]

LOCAL_FOLDER = "Artists"
DRIVE_TARGET_FOLDER = "Artists"
PARENT_DRIVE_ID = "root"
LISTS_FOLDER = "lists"
# Log privado de los runs (en Drive, lists/run_log.txt). Lo gestiona solo
# scripts/save_log.py: download/upload lo ignoran.
RUN_LOG_NAME = "run_log.txt"

# ID directo de la carpeta `Artists` en Drive. Imprescindible cuando se usa
# Service Account, porque el SA no ve la carpeta bajo su 'root' (está en
# "Shared with me"). Si no se setea, caemos al lookup por nombre desde 'root'
# (modo legacy con auth de usuario normal).
ARTISTS_FOLDER_ID = os.environ.get("ARTISTS_FOLDER_ID", "").strip() or None

# Safety net contra paginación infinita
MAX_PAGES_PER_LOOP = 300
# Backoff escalado ante rate limit detectado.
# Scraper: corto (185s total) — preferimos abortar el artista y seguir.
# Writer: largo (~55min total) — los capítulos rate-limited no son recuperables
# si el writer aborta antes de tiempo (history.json ya tiene el cambio del scrape).
RATE_LIMIT_BACKOFF = [5, 15, 45, 120]
WRITER_RATE_LIMIT_BACKOFF = [30, 120, 300, 900, 1800]

# Flag opcional al final de una línea de artists.txt. Un artista read_only se
# scrapea y se registra en history.json/final_list.txt, pero sus capítulos
# NUNCA se descargan: se funden en el histórico como si ya estuvieran guardados.
READ_ONLY_FLAG = "read_only"


def parse_artists_file(path):
    """Lee artists.txt y devuelve lista de (url, read_only: bool).

    Formato por línea: la URL, opcionalmente seguida de flags separados por
    espacios. Hoy el único flag es `read_only`. Líneas vacías se ignoran.
    """
    entries = []
    if not os.path.exists(path):
        return entries
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            url = parts[0]
            flags = parts[1:]
            entries.append((url, READ_ONLY_FLAG in flags))
    return entries
