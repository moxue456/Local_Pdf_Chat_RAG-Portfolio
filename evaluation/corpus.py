"""Deterministic synthetic fixture corpus. No real business documents."""

from hashlib import sha256
from pathlib import Path

from core.evidence import Evidence


PAGES = {
    "atlas-a.pdf": [
        "Atlas A pump AX-17: rated pressure 210 bar. Filter service interval: 500 operating hours.",
        "Atlas A pump AX-17: relief valve setpoint 230 bar. Use ISO VG 46 hydraulic oil.",
    ],
    "atlas-b.pdf": [
        "Atlas B pump BX-17: rated pressure 180 bar. Filter service interval: 250 operating hours.",
        "Atlas B pump BX-17: relief valve setpoint 200 bar. Use ISO VG 32 hydraulic oil.",
    ],
}
TEXT = {
    "atlas-a-bulletin.txt": "Atlas A AX-17 filter service interval is 400 operating hours. No revision date is specified.",
    "warehouse.md": "Warehouse stock: Atlas A filter F-44 has 12 units. Atlas B filter F-32 has 3 units.",
    "alarm-codes.txt": "Alarm HX-04 means low reservoir oil level. Alarm HX-09 means high oil temperature.",
}


def pdf_bytes(pages):
    """Build a fixed, text-only ASCII PDF with one short line per page."""
    kids = " ".join(f"{4 + 2 * index} 0 R" for index in range(len(pages)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for index, page in enumerate(pages):
        text = page.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 10 Tf 10 50 Td ({text}) Tj ET".encode("ascii")
        objects.extend([
            (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 650 100] "
             f"/Contents {5 + 2 * index} 0 R /Resources << /Font << /F1 3 0 R >> >> >>").encode(),
            f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
        ])
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(pdf)
    size = len(objects) + 1
    pdf.extend(f"xref\n0 {size}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(pdf)


def documents():
    return {**{name: pdf_bytes(pages) for name, pages in PAGES.items()},
            **{name: text.encode("utf-8") for name, text in TEXT.items()}}


def evidence_manifest():
    records = {}
    for name, data in documents().items():
        document_id = "doc_" + sha256(name.encode("utf-8") + b"\0" + data).hexdigest()
        texts = PAGES[name] if name in PAGES else [TEXT[name]]
        for index, text in enumerate(texts):
            page = index + 1 if name in PAGES else None
            metadata = {"source": name, "doc_id": document_id, "page": page,
                        "location": f"第 {page} 页" if page is not None else "全文"}
            evidence = Evidence.from_hit(text, f"{document_id}_chunk_{index}", metadata)
            records[(name, page)] = evidence
    return records


def write_corpus(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name, data in documents().items():
        with (directory / name).open("xb") as file:
            file.write(data)
