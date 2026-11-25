"""
文档加载器 —— 多格式文档文本提取

学习要点：
- 了解不同文档格式（PDF、Word、Excel、PPT）的解析方式
- 理解 RAG 第一步：将非结构化文档转换为纯文本
"""

from io import BytesIO
from pathlib import Path
from typing import NamedTuple


SUPPORTED_EXTENSIONS = (".pdf", ".txt", ".md", ".docx", ".xlsx", ".xls", ".pptx")


class DocumentPart(NamedTuple):
    location: str
    text: str
    page: int | None = None


def extract_text(file, filename=None):
    """Read a path or a seekable upload into ordered, located document parts."""
    filename = filename or Path(file).name
    extension = Path(filename).suffix.lower()
    if extension == ".pdf":
        import pdfplumber

        parts = []
        with pdfplumber.open(file) as pdf:
            for number, page in enumerate(pdf.pages, 1):
                text = page.extract_text() or ""
                rows = [" | ".join(cell or "" for cell in row)
                        for table in page.extract_tables() for row in table
                        if any(cell and cell.strip() for cell in row)]
                parts.append(DocumentPart(f"第 {number} 页", "\n".join([text, *rows]), number))
        return parts
    if extension in (".txt", ".md"):
        if isinstance(file, (str, Path)):
            text = Path(file).read_text(encoding="utf-8")
        else:
            text = file.read().decode("utf-8")
        return [DocumentPart("全文", text)]
    # Python 3.10 multipart spools lack the IO methods used by ZIP readers.
    if extension in (".docx", ".xlsx", ".xls", ".pptx") and not isinstance(file, (str, Path)):
        if not hasattr(file, "seekable"):
            file = BytesIO(file.read())
    if extension == ".docx":
        from docx import Document

        return [DocumentPart(f"第 {number} 段", paragraph.text)
                for number, paragraph in enumerate(Document(file).paragraphs, 1)]
    if extension in (".xlsx", ".xls"):
        import pandas as pd

        engine = "openpyxl" if extension == ".xlsx" else "xlrd"
        with pd.ExcelFile(file, engine=engine) as workbook:
            parts = []
            for name in workbook.sheet_names:
                sheet = workbook.parse(name)
                if len(sheet.columns):
                    parts.append(DocumentPart(f"工作表 {name}", sheet.to_string(index=False)))
            return parts
    if extension == ".pptx":
        from pptx import Presentation

        return [DocumentPart(f"第 {number} 张幻灯片",
                             "\n".join(shape.text for shape in slide.shapes if hasattr(shape, "text")))
                for number, slide in enumerate(Presentation(file).slides, 1)]
    return []
