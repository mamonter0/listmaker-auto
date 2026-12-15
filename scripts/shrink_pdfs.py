"""Comprime las fotos de los PDFs pesados que ya están en Drive.

Los capítulos nuevos ya salen comprimidos del writer; esto es para los
anteriores. Sustituye el contenido del mismo fichero (mismo nombre, carpeta e
id), así que Drive guarda la versión anterior 30 días por si hay que volver
atrás. Aquí nunca se quitan fotos, solo se comprimen. No toca el foro.

USO:
    python scripts/shrink_pdfs.py                     # solo cuenta
    python scripts/shrink_pdfs.py --apply --limit 3   # comprime los 3 más pesados
    python scripts/shrink_pdfs.py --apply             # todos
    python scripts/shrink_pdfs.py --undo-since 2026-12-15   # deshace lo comprimido desde ese día
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import PDF_SHRINK_OVER_MB
from src.drive_auth import get_drive
from src.drive_lists import pdf_files, with_retries
from src.runlog import public
from src.shrink import MB, shrink_pdf


def undo(drive, since):
    """Devuelve a su versión anterior los PDFs comprimidos desde *since*.

    Solo toca los que Drive conserva en una versión más pesada que la actual.
    Pasados unos 30 días Drive borra las versiones viejas y ya no se puede.
    """
    service, http = drive.auth.service, drive.auth.Get_Http_Object()
    changed = [(path, f) for path, f in pdf_files(drive) if f["modifiedDate"][:10] >= since]
    restored = errors = 0
    with tempfile.TemporaryDirectory() as tmp:
        local = os.path.join(tmp, "capitulo.pdf")
        for path, f in changed:
            name = f"{' / '.join(path)} / {f['title']}"
            try:
                revs = with_retries(
                    lambda: service.revisions().list(fileId=f["id"]).execute(http=http)["items"],
                    "Error leyendo versiones")
                old = max(revs, key=lambda r: int(r.get("fileSize", 0)))
                size = int(old.get("fileSize", 0))
                if size <= int(f["fileSize"]):
                    continue  # capítulo nuevo o nunca comprimido
                resp, content = http.request(old["downloadUrl"])
                if resp.status != 200 or len(content) != size:
                    raise ValueError(f"no se pudo bajar la versión anterior (HTTP {resp.status})")
                with open(local, "wb") as out:
                    out.write(content)
                with_retries(lambda: replace_content(drive, f["id"], local), "Error subiendo")
                restored += 1
                print(f"   {int(f['fileSize']) / MB:6.1f} -> {size / MB:5.1f} MB  {name}")
            except Exception as e:
                errors += 1
                print(f"   ERROR {type(e).__name__}: {e}  {name}")
    public(f"Restaurados {restored} PDFs a su versión anterior ({errors} errores).")
    return errors


def replace_content(drive, file_id, local):
    """Sustituye el contenido del fichero y devuelve su tamaño en Drive."""
    gfile = drive.CreateFile({"id": file_id})
    gfile.SetContentFile(local)
    gfile.Upload()
    return int(gfile["fileSize"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="como mucho N ficheros (0 = todos)")
    ap.add_argument("--undo-since", metavar="AAAA-MM-DD", help="deshacer lo comprimido desde ese día")
    args = ap.parse_args()

    drive = get_drive()
    if args.undo_since:
        sys.exit(1 if undo(drive, args.undo_since) else 0)
    heavy = [(int(f.get("fileSize", 0)), path, f) for path, f in pdf_files(drive)]
    heavy = sorted((x for x in heavy if x[0] > PDF_SHRINK_OVER_MB * MB), key=lambda x: -x[0])
    public(f"{len(heavy)} PDFs de más de {PDF_SHRINK_OVER_MB} MB: {sum(x[0] for x in heavy) / MB:.0f} MB.")
    if not args.apply:
        for size, path, f in heavy:
            print(f"   {size / MB:6.1f} MB  {' / '.join(path)} / {f['title']}")
        return

    if args.limit:
        heavy = heavy[: args.limit]
    done = same = errors = total_before = total_after = 0
    with tempfile.TemporaryDirectory() as tmp:
        local = os.path.join(tmp, "capitulo.pdf")
        for i, (size, path, f) in enumerate(heavy, 1):
            name = f"{' / '.join(path)} / {f['title']}"
            try:
                with_retries(lambda: drive.CreateFile({"id": f["id"]}).GetContentFile(local), "Error descargando")
                if os.path.getsize(local) != size:
                    raise ValueError("descarga incompleta")
                before, after, how = shrink_pdf(local, allow_remove=False)
                if how == "igual":
                    same += 1
                    print(f"   Sin cambios: {name}")
                    continue

                if with_retries(lambda: replace_content(drive, f["id"], local), "Error subiendo") != after:
                    raise ValueError("el tamaño en Drive no coincide con el comprimido")
                done += 1
                total_before += before
                total_after += after
                print(f"   {before / MB:6.1f} -> {after / MB:5.1f} MB  {name}")
            except Exception as e:
                errors += 1
                print(f"   ERROR {type(e).__name__}: {e}  {name}")
            if i % 50 == 0:
                public(f"   {i}/{len(heavy)}...")
    public(
        f"Comprimidos {done} PDFs: {total_before / MB:.0f} MB -> {total_after / MB:.0f} MB "
        f"({same} sin cambios, {errors} errores)."
    )
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
