"""Comprime las fotos de los PDFs pesados que ya están en Drive.

Los capítulos nuevos ya salen comprimidos del writer; esto es para los
anteriores. Sustituye el contenido del mismo fichero (mismo nombre, carpeta e
id), así que Drive guarda la versión anterior 30 días por si hay que volver
atrás. Aquí nunca se quitan fotos, solo se comprimen. No toca el foro.

USO:
    python scripts/shrink_pdfs.py                     # solo cuenta
    python scripts/shrink_pdfs.py --apply --limit 3   # comprime los 3 más pesados
    python scripts/shrink_pdfs.py --apply             # todos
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="como mucho N ficheros (0 = todos)")
    args = ap.parse_args()

    drive = get_drive()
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

                def upload():
                    gfile = drive.CreateFile({"id": f["id"]})
                    gfile.SetContentFile(local)
                    gfile.Upload()
                    return int(gfile["fileSize"])

                if with_retries(upload, "Error subiendo") != after:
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
