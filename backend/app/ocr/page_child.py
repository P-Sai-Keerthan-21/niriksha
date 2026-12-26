"""Child process that recognises the text of one scanned PDF or picture, page by page.

    python -m app.ocr.page_child read <first page> <path>
    python -m app.ocr.page_child picture <page> <path>

Evidence is untrusted, so it is opened here, under a memory and a time limit. The models
are part of the installed package: nothing is loaded from a network.

Output, one JSON value per line: {"sha256": ..., "pages": ...}, then {"page": n, "pieces":
[...]} or {"page": n, "failed": true} as soon as a page is done, and at the end {"end": true}
or {"error": code}. "picture" gives {"png": base64} instead of the pages.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from app.child_process import limit_this_process
from app.parsers.source_file import ImportFileError

MEMORY_BYTES = 3 * 1024 * 1024 * 1024
CPU_SECONDS = 4 * 60 * 60  # of all cores together, for a long file
MAX_BYTES = 256 * 1024 * 1024
MAX_PAGES = 500
MAX_PIXELS = 60_000_000
READ_SIDE, SHOWN_SIDE = 2400, 1400  # longest side in pixels


class Document:
    """The pages of a file as pictures."""

    def __init__(self, content: bytes) -> None:
        self._pdf: Any = None
        self._image: Any = None
        if b"%PDF-" in content[:1024]:
            import pypdfium2

            self._pdf = pypdfium2.PdfDocument(content)
            self.pages = len(self._pdf)
        else:
            from PIL import Image

            Image.MAX_IMAGE_PIXELS = MAX_PIXELS
            self._image = Image.open(io.BytesIO(content), formats=(
                "PNG", "JPEG", "TIFF", "GIF", "BMP", "WEBP"))
            self.pages = getattr(self._image, "n_frames", 1)
        if not 1 <= self.pages <= MAX_PAGES:
            raise ImportFileError("TOO_MANY_PAGES" if self.pages else "FILE_DAMAGED")

    def picture(self, page: int, side: int) -> Any:
        """Page ``page``, from 1, as an RGB picture whose longest side is at most ``side``."""
        from PIL import Image, ImageOps

        if self._pdf is not None:
            shown = self._pdf[page - 1]
            width, height = shown.get_size()
            return shown.render(scale=side / max(width, height, 1)).to_pil().convert("RGB")
        self._image.seek(page - 1)
        if self._image.width * self._image.height > MAX_PIXELS:
            raise ImportFileError("PICTURE_TOO_LARGE")
        picture = ImageOps.exif_transpose(self._image)
        if picture.mode in ("RGBA", "LA", "P"):
            picture = picture.convert("RGBA")
            white = Image.new("RGBA", picture.size, "white")
            picture = Image.alpha_composite(white, picture)
        picture = picture.convert("RGB")
        picture.thumbnail((side, side))
        return picture


def _open(path: Path) -> tuple[str, Document]:
    with path.open("rb") as handle:
        content = handle.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ImportFileError("FILE_TOO_LARGE")
    return hashlib.sha256(content).hexdigest(), Document(content)


def read(path: Path, first: int, send: Any) -> None:
    digest, document = _open(path)
    send({"sha256": digest, "pages": document.pages})
    if first > document.pages:
        return
    import numpy
    from rapidocr_onnxruntime import RapidOCR

    from app.ocr.pages import Found, arrange

    # Its default would drop text below 50 percent without a word. The officer has to see it.
    engine = RapidOCR(text_score=0)
    for page in range(first, document.pages + 1):
        try:
            picture = document.picture(page, READ_SIDE)
            found, _ = engine(numpy.asarray(picture))
            pieces = arrange([Found(c, str(text), float(sure)) for c, text, sure in found or ()],
                             picture.width)
            send({"page": page, "pieces": [p.model_dump() for p in pieces]})
        except MemoryError:
            raise
        except Exception:  # one bad page does not stop the others
            send({"page": page, "failed": True})


def show(path: Path, page: int, send: Any) -> None:
    digest, document = _open(path)
    send({"sha256": digest, "pages": document.pages})
    if not 1 <= page <= document.pages:
        raise ImportFileError("NO_SUCH_PAGE")
    out = io.BytesIO()
    # Drawn again: nothing of the original file is passed on.
    document.picture(page, SHOWN_SIDE).save(out, "PNG", optimize=True)
    send({"png": base64.b64encode(out.getvalue()).decode("ascii")})


def main(mode: str, page: str, path: str) -> None:
    out = sys.stdout.buffer
    sys.stdout = open(os.devnull, "w")  # nothing a library prints may enter the protocol
    logging.disable(logging.CRITICAL)

    def send(message: object) -> None:
        out.write(json.dumps(message).encode() + b"\n")
        out.flush()

    try:
        limit_this_process(MEMORY_BYTES, CPU_SECONDS)
        (read if mode == "read" else show)(Path(path), int(page), send)
        send({"end": True})
    except ImportFileError as problem:
        send({"error": problem.code})
    except MemoryError:
        send({"error": "FILE_TOO_COMPLEX"})
    except Exception:  # the message could contain file content
        send({"error": "FILE_DAMAGED"})


if __name__ == "__main__":
    main(*sys.argv[-3:])
