"""
文本分块器 —— 将长文本切分为检索友好的片段

学习要点：
- chunk_size：每个片段的最大字符数。过大则检索粒度粗，过小则上下文缺失
- chunk_overlap：相邻片段的重叠字符数。避免关键信息被切断
- separators：按优先级尝试的分割符。中文文档应包含中文标点
"""

from langchain_text_splitters import RecursiveCharacterTextSplitter
from config import CHUNK_SIZE, CHUNK_OVERLAP


def split_text(parts, chunk_size=None, chunk_overlap=None):
    """Split within each document part, retaining its location and PDF page."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE if chunk_size is None else chunk_size,
        chunk_overlap=CHUNK_OVERLAP if chunk_overlap is None else chunk_overlap,
        separators=["\n\n", "\n", "?", "?", "?", "?", " ", ""],
    )
    return [part._replace(text=chunk)
            for part in parts for chunk in splitter.split_text(part.text)]
