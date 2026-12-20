import asyncio
import shutil
from pathlib import Path

import pytest

from bloom.surface.capture import read_document


async def test_text_import_and_unsupported_type(tmp_path: Path) -> None:
    path = tmp_path / "course.md"
    await asyncio.to_thread(path.write_text, "# My actual course\nPhotosynthesis.")
    assert "Photosynthesis" in await read_document(path)
    other = tmp_path / "image.png"
    await asyncio.to_thread(other.write_bytes, b"not a document")
    with pytest.raises(ValueError, match="Supported files"):
        await read_document(other)


def pdf_bytes() -> bytes:
    stream = b"BT /F1 12 Tf 50 700 Td (A real textual PDF course.) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"
        ),
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    data = b"%PDF-1.4\n"
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(data)
    data += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    data += b"".join(f"{offset:010} 00000 n \n".encode() for offset in offsets)
    data += f"trailer\n<< /Root 1 0 R /Size {len(objects) + 1} >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return data


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext is an optional system dependency")
async def test_actual_pdf_text_extraction(tmp_path: Path) -> None:
    path = tmp_path / "course.pdf"
    await asyncio.to_thread(path.write_bytes, pdf_bytes())
    assert "A real textual PDF course." in await read_document(path)
