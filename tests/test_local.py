"""Pruebas locales con Drive y navegador simulados: no tocan Drive ni el foro.

USO:
    python tests/test_local.py
"""
import json, os, sys, tempfile, time
os.environ.update(FORUM_BASE_URL="https://example.invalid/"); os.environ.pop("JOB_START", None); os.environ.pop("GITHUB_OUTPUT", None)
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [R, os.path.join(R, "scripts")]
os.chdir(tempfile.mkdtemp()); os.makedirs("lists")
import reconcile as rc, src.uploader as up, src.writer as wr, src.drive_lists as dl
fails = 0
def ok(n, c):
    global fails; fails += not c; print("OK   " if c else "FALLO", n)
W = lambda n, d: json.dump(d, open(f"lists/{n}", "w", encoding="utf-8"))
L = lambda n: json.load(open(f"lists/{n}", encoding="utf-8"))
url = "https://example.invalid/members/a.1/"
open("lists/artists.txt", "w").write(url + "\n"); W("artists_index.json", {"A": url})
open("lists/deltas.jsonl", "w", encoding="utf-8").write(json.dumps({"timestamp": "t", "chapters_added": {"A": {"H: 1": ["uno", "dos?", "tres", "cuatro", "cinco"]}}}) + "\n")
disk = {"i1": "uno", "i2": "dos", "i3": "tres", "i4": "cuatro"}; state = {}
rc.get_drive = lambda: None
rc.pdf_files = lambda d: [(["A", "H 1"], {"id": i, "title": f"2026-01-01_00-00_{t}.pdf"}) for i, t in disk.items()]
rc.file_state = lambda d, i: state.get(i, "existe")
def run(*a): sys.argv = ["x", *a]; rc.main()
run()
ok("nunca subido -> se reencola", L("pending_chapters.json") == {"A": {"H: 1": ["cinco"]}})
ok("apunta los 4 que estan", sorted(L("drive_seen.json").values()) == ["i1", "i2", "i3", "i4"])
W("pending_chapters.json", {}); disk.update(i5="cinco"); run()
for i in ("i1", "i2", "i3"): disk.pop(i)
state.update(i1="borrado", i2="existe", i3="?")
run("--dry-run"); ok("simulacro no escribe", not os.path.exists("lists/lost_chapters.json") and L("pending_chapters.json") == {})
run(); lost = L("lost_chapters.json")
ok("borrado a mano -> no vuelve y queda apuntado", [x["chapter"] for x in lost] == ["uno"] and L("pending_chapters.json") == {})
ok("movido o sin respuesta de Drive -> ni se baja ni se da por borrado", len(lost) == 1 and not L("reconcile_status.json")["missing"])
run(); ok("repetir no lo duplica", len(L("lost_chapters.json")) == 1)
open("lists/deltas.jsonl", "a", encoding="utf-8").write(json.dumps({"timestamp": "u", "chapters_added": {"A": {"H": [f"c{i}" for i in range(40)]}}}) + "\n")
for i in range(40): disk[f"x{i}"] = f"c{i}"
old = rc.pdf_files; rc.pdf_files = lambda d: [((["A", "H 1"] if not i.startswith("x") else ["A", "H"]), {"id": i, "title": t + ".pdf"}) for i, t in disk.items()]
run(); [(disk.pop(f"x{i}"), state.update({f"x{i}": "borrado"})) for i in range(40)]; run()
ok("borrar un hilo entero (40) no bloquea ni reencola", L("reconcile_status.json")["blocked"] is False and len(L("lost_chapters.json")) == 41 and L("pending_chapters.json") == {})
u = up.GDriveUploader(drive=object()); u.uploaded = [(os.path.join("Artists", "A", "H 1", "Extras", "2026-02-02_10-00_nuevo.pdf"), "n1")]; u._remember_uploaded()
ok("la subida apunta el id (tambien en categorias)", L("drive_seen.json")["A|H 1|nuevo"] == "n1" and L("drive_seen.json")["A|H 1|cuatro"] == "i4")
class Err(Exception):
    def __init__(s, c): s.resp = type("r", (), {"status": c})
def drv(r):
    class S:
        def files(s): return s
        def get(s, **k): return s
        def execute(s, http=None):
            if isinstance(r, Exception): raise r
            return r
    return type("D", (), {"auth": type("A", (), {"service": S(), "Get_Http_Object": lambda s: None})()})()
ok("file_state", [dl.file_state(drv(x), "i") for x in ({"labels": {"trashed": True}}, {"labels": {"trashed": False}}, Err(404), Err(500))] == ["borrado", "existe", "borrado", "?"])
# limite de tiempo en el writer
wr.time.sleep = lambda s: None
def writer(after):
    w = wr.Writer.__new__(wr.Writer); n = [0]
    w.saved = w.failed = w.shrunk = w.bytes_saved = 0; w.attempts, w.lost, w._failed_now, w._gone_now = {}, [], [], []
    w.load_cookies = w._driver_alive = lambda: True; w.driver = type("X", (), {"get": lambda s, u: None})()
    w.parse_deltas_jsonl = lambda: {"A": {"H1": ["__ALL__"], "H2": ["__ALL__"]}}
    w.resolve_artist_url = lambda *a: "u"; w.find_thread_urls_for_artist = lambda u: {"H1": "1", "H2": "2"}
    w.get_all_chapter_urls = lambda u: {f"c{i}": {"url": "x", "category": ""} for i in range(4)}
    w._safe_get = lambda u: True; w.get_post_datetime = lambda: None
    def pr(p):
        w.saved += 1; n[0] += 1
        if n[0] == after: os.environ["JOB_START"] = str(time.time() - 256 * 60)
        return True
    w.isolate_and_print = pr; os.environ["JOB_START"] = str(time.time()); W("pending_chapters.json", {}); w.run(); return w.saved, L("pending_chapters.json")
ok("se agota el tiempo: para y guarda el resto", writer(2) == (2, {"A": {"H1": ["c2", "c3"], "H2": ["__ALL__"]}}))
ok("con tiempo de sobra lo baja todo", writer(99) == (8, {}))
os.environ.pop("JOB_START"); w = wr.Writer.__new__(wr.Writer); ok("sin JOB_START no hay limite", w._out_of_time() is False)

# subida a Drive: reintentos sin duplicar, y descarga incompleta
import src.downloader as down
up.RETRY_DELAYS = dl.RETRY_DELAYS = (0, 0, 0)
class Drive:
    def __init__(s, up_fail=0, list_fail=0, lands=False): s.up_fail, s.list_fail, s.lands, s.files = up_fail, list_fail, lands, []
    def CreateFile(s, meta): return File(s, meta)
    def ListFile(s, q): return type("Q", (), {"GetList": lambda _: s.listing(q["q"])})()
    def listing(s, q):
        if s.list_fail: s.list_fail -= 1; raise OSError("HttpError 500")
        return [f for f in s.files if f"title='{f['title']}'" in q]
class File(dict):
    def __init__(s, d, meta): super().__init__(meta); s.d = d
    def SetContentFile(s, p): pass
    def Upload(s):
        fail = s.d.up_fail > 0; s.d.up_fail -= fail
        if not fail or s.d.lands: s["id"] = f"f{len(s.d.files)}"; s.d.files.append(s)
        if fail: raise ValueError("Expecting value: line 1 column 1 (char 0)")
def send(**k): d = Drive(**k); return up.GDriveUploader(drive=d)._upload_file("a.pdf", "a.pdf", "P"), len(d.files)
ok("falla 2 veces y luego sube", send(up_fail=2) == ("f0", 1))
ok("falla siempre -> None", send(up_fail=99) == (None, 0))
ok("llego pese al error -> no duplica", send(up_fail=1, lands=True) == ("f0", 1))
os.makedirs("Artists/A/H"); [open(f"Artists/A/H/{n}.pdf", "w").close() for n in "ab"]
u = up.GDriveUploader(drive=Drive(list_fail=99)); u.upload_recursive("Artists", "R"); ok("listado caido -> cuenta los 2 PDFs como error", (u.pdfs, u.errors) == (0, 2))
u = up.GDriveUploader(drive=Drive(list_fail=2)); u.upload_recursive("Artists", "R"); ok("listado se recupera -> sube los 2", (u.pdfs, u.errors, len(u.uploaded)) == (2, 0, 2))
down.ARTISTS_FOLDER_ID = "R"; g = down.GDriveDownloader(drive=Drive(list_fail=99)); ok("Drive caido al bajar el estado -> False", g.run() is False)
g = down.GDriveDownloader(drive=Drive()); ok("sin history.json -> False", g.run() is False)

# Chrome colgado en la primera carga
import pickle, src.scraper as sc
pickle.dump([{"name": "x", "value": "v"}], open("lists/session.cookies", "wb"))
class Chrome:
    current_url, title = "https://example.invalid/", "Foro"
    def __init__(s, hang): s.hang = hang
    def get(s, u):
        if s.hang: raise OSError("Read timed out")
    add_cookie = refresh = quit = lambda s, *a: None
    def find_elements(s, *a): return []
for cls in (sc.ListMaker, wr.Writer):
    for a, b, want in ((0, 0, True), (1, 0, True), (1, 1, False)):
        bot = cls.__new__(cls); bot.driver = Chrome(a); bot._build_driver = lambda: setattr(bot, "driver", Chrome(b))
        ok(f"{cls.__name__}.load_cookies cuelga={a}{b} -> {want}", bot.load_cookies() is want)

# compresion de fotos, con un PDF generado aqui
import pymupdf, src.shrink as sh
def pdf(side):
    d = pymupdf.open(); p = d.new_page(); p.insert_text((50, 50), "Texto del capitulo"); pix = pymupdf.Pixmap(pymupdf.csRGB, side, side, os.urandom(side * side * 3), False)
    p.insert_image((50, 80, 350, 380), pixmap=pix); d.save("c.pdf"); d.close(); return "c.pdf"
b, a, how = sh.shrink_pdf(pdf(1500)); ok(f"comprime ({b // 1024} -> {a // 1024} KB)", how == "comprimido" and a < b * 0.5)
ok("repetir no recomprime", sh.shrink_pdf("c.pdf")[2] == "igual")
sh.PDF_MAX_MB = 0.01; ok("si ni asi baja, sin fotos", sh.shrink_pdf(pdf(1500))[2] == "sin fotos"); ok("allow_remove=False las conserva", sh.shrink_pdf(pdf(1500), allow_remove=False)[2] == "comprimido")
open("mal.pdf", "wb").write(b"%PDF-" + os.urandom(2 * sh.MB)); n = os.path.getsize("mal.pdf"); w.shrunk = 0; w._shrink("mal.pdf"); ok("PDF corrupto: queda el original", os.path.getsize("mal.pdf") == n and not w.shrunk)

print(f"\nFallos: {fails}")
sys.exit(bool(fails))
