"""
Vector database utilities for AI Partner skill.

This module provides functions to query the vector database programmatically.
"""

import os
from pathlib import Path
from typing import List, Dict, Optional
import chromadb
from sentence_transformers import SentenceTransformer


# Remote model name (optional fallback)
REMOTE_MODEL_NAME = "BAAI/bge-m3"


def find_project_root():
    """
    Find project root by looking for models/ or notes/ directory.
    Walks up from current script location.
    """
    current = Path(__file__).parent.absolute()

    # Walk up to find project root (max 10 levels)
    for _ in range(10):
        if (current / "models").exists() or (current / "notes").exists():
            return current
        parent = current.parent
        if parent == current:  # Reached filesystem root
            break
        current = parent

    # Fallback: assume 4 levels up from .claude/skills/*/scripts/
    return Path(__file__).parent.parent.parent.parent.parent


def get_model_path(*, auto_download: bool = True, allow_remote_fallback: bool = False) -> str:
    """
    Get the model path. Uses project root's models/bge-m3.
    Supports both direct download and ModelScope's snapshot_download structure.

    Default behavior is **ModelScope-first** (China-friendly):
    - If local model exists, use it.
    - Otherwise, try to download via ModelScope automatically.
    - If download fails, raise with clear instructions (unless allow_remote_fallback=True).
    """
    project_root = find_project_root()

    models_root = project_root / "models" / "bge-m3"

    candidates = [
        models_root,  # direct: models/bge-m3/config.json
        models_root / "BAAI" / "bge-m3",  # ModelScope: models/bge-m3/BAAI/bge-m3/config.json
        models_root / "hub" / "BAAI" / "bge-m3",  # alt ModelScope: models/bge-m3/hub/BAAI/bge-m3/config.json
    ]

    def _pick_existing() -> Optional[str]:
        for candidate in candidates:
            if candidate.exists() and (candidate / "config.json").exists():
                return str(candidate.absolute())
        return None

    existing = _pick_existing()
    if existing:
        return existing

    if auto_download:
        try:
            from model_download import snapshot_download_quiet

            print("未在本地找到嵌入模型，正在通过 ModelScope 下载（BAAI/bge-m3）...（静默模式，日志写入 ./models/bge-m3-download.log）")
            models_root.mkdir(parents=True, exist_ok=True)
            snapshot_download_quiet(
                "BAAI/bge-m3",
                cache_dir=models_root,
                log_file=project_root / "models" / "bge-m3-download.log",
            )
        except Exception as exc:
            if allow_remote_fallback:
                print(f"ModelScope 下载失败（{exc}），将回退到远程模型：{REMOTE_MODEL_NAME}")
                return REMOTE_MODEL_NAME

            raise RuntimeError(
                "未找到嵌入模型（bge-m3），且通过 ModelScope 自动下载失败。\n"
                "处理方式：\n"
                "1) 确认当前网络可访问 ModelScope。\n"
                "2) 手动下载（推荐二选一），完成后重试：\n"
                "   - Windows：./venv/Scripts/python .claude/skills/soul-scribe/scripts/model_download.py\n"
                "   - macOS/Linux：./venv/bin/python .claude/skills/soul-scribe/scripts/model_download.py\n"
                "   - modelscope download --model BAAI/bge-m3\n"
            ) from exc

        existing = _pick_existing()
        if existing:
            return existing

    if allow_remote_fallback:
        return REMOTE_MODEL_NAME

    raise RuntimeError(
        "在 ./models/bge-m3 中未找到可用的嵌入模型（bge-m3）。\n"
        "请通过 ModelScope 下载到 ./models/bge-m3 后重试。"
    )


class NoteRetriever:
    """Handle vector database operations for note retrieval."""

    def __init__(self, db_path: str = "./vector_db"):
        """
        Initialize the retriever with a database path.

        Args:
            db_path: Path to ChromaDB database
        """
        self.db_path = db_path
        self.model = None
        self.client = None
        self.collection = None

    def _ensure_initialized(self):
        """Lazy initialization of model and database connection."""
        if self.model is None:
            model_path = get_model_path()
            self.model = SentenceTransformer(model_path)

        if self.client is None:
            try:
                self.client = chromadb.PersistentClient(path=self.db_path)
                self.collection = self.client.get_collection("notes")
            except Exception as e:
                raise RuntimeError(
                    f"Failed to connect to database at {self.db_path}. "
                    f"Please run init_vector_db.py first. Error: {e}"
                )

    def query(self, query: str, top_k: int = 5) -> List[Dict[str, str]]:
        """
        Query the vector database for similar notes.

        Args:
            query: Query text
            top_k: Number of results to return

        Returns:
            List of dicts with 'content', 'path', 'filename' keys
        """
        self._ensure_initialized()

        # Generate query embedding
        query_embedding = self.model.encode(query).tolist()

        # Query collection
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k
        )

        # Format results
        similar_notes = []
        if results['documents'] and results['documents'][0]:
            for i in range(len(results['documents'][0])):
                metadata = results['metadatas'][0][i]
                similar_notes.append({
                    'content': results['documents'][0][i],
                    'filepath': metadata.get('filepath', ''),
                    'filename': metadata.get('filename', ''),
                    'date': metadata.get('date', ''),
                    'chunk_id': metadata.get('chunk_id', ''),
                    'chunk_type': metadata.get('chunk_type', ''),
                })

        return similar_notes


def get_relevant_notes(query: str, db_path: str = "./vector_db", top_k: int = 5) -> List[Dict[str, str]]:
    """
    Convenience function to retrieve relevant notes.

    Args:
        query: Query text
        db_path: Path to vector database
        top_k: Number of results to return

    Returns:
        List of dicts with 'content', 'path', 'filename' keys
    """
    retriever = NoteRetriever(db_path)
    return retriever.query(query, top_k)
