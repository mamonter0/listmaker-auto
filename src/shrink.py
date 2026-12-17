"""Reduce los PDFs pesados comprimiendo sus fotos, para que Drive no se llene.

Chrome guarda las imágenes PNG/WebP sin pérdida, a tamaño original: unos pocos
capítulos con ilustraciones ocupaban más que miles de capítulos de texto. Al
recomprimirlas (JPEG a resolución de lectura) el PDF se queda en torno al 8 %
sin que se note. El texto no se toca.
"""
import os

from .config import PDF_MAX_MB, PDF_SHRINK_OVER_MB, PDF_SHRINK_STEPS

MB = 1024 * 1024
MARK = "fotos-comprimidas"  # en los metadatos del PDF, para no comprimirlo dos veces


def _texts(doc):
    return [page.get_text() for page in doc]


def _remove_images(doc):
    for page in doc:
        for img in page.get_images(full=True):
            page.delete_image(img[0])


def shrink_pdf(path, allow_remove=True):
    """Comprime *path* en su sitio si pesa más de PDF_SHRINK_OVER_MB.

    Prueba los ajustes de PDF_SHRINK_STEPS hasta bajar de PDF_MAX_MB. Si ni con
    el último lo consigue y *allow_remove* es True, quita las fotos. Ante
    cualquier duda (error, texto o páginas distintos, no ahorra) deja el
    original. Devuelve (bytes antes, bytes después, cómo) con cómo = "igual",
    "comprimido" o "sin fotos".
    """
    before = os.path.getsize(path)
    if before <= PDF_SHRINK_OVER_MB * MB:
        return before, before, "igual"

    import pymupdf  # aquí, para que un fallo al importarlo no impida guardar el PDF

    tmp = path + ".tmp"
    steps = [("comprimido", s) for s in PDF_SHRINK_STEPS]
    if allow_remove:
        steps.append(("sin fotos", None))
    best = None
    try:
        with pymupdf.open(path) as doc:
            if MARK in (doc.metadata.get("keywords") or ""):
                return before, before, "igual"
            original = _texts(doc)
        for how, step in steps:
            with pymupdf.open(path) as doc:
                if step is None:
                    _remove_images(doc)
                else:
                    dpi, quality = step
                    doc.rewrite_images(dpi_threshold=dpi + 10, dpi_target=dpi, quality=quality)
                doc.set_metadata({**doc.metadata, "keywords": MARK})
                doc.ez_save(tmp)
            with pymupdf.open(tmp) as doc:
                if _texts(doc) != original:
                    raise ValueError("el texto cambia al comprimir")
            size = os.path.getsize(tmp)
            if size < (best[0] if best else before):
                os.replace(tmp, path + ".best")
                best = (size, how)
            if best and best[0] <= PDF_MAX_MB * MB:
                break
        # Menos de un 10 % no compensa la pérdida de calidad.
        if best and best[0] < before * 0.9:
            os.replace(path + ".best", path)
            return before, best[0], best[1]
        return before, before, "igual"
    finally:
        for leftover in (tmp, path + ".best"):
            if os.path.exists(leftover):
                os.remove(leftover)
