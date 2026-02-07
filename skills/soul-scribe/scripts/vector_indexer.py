"""
Vector database utilities for indexing chunks.

This module provides core functionality to:
1. Accept chunks conforming to chunk_schema
2. Generate embeddings using bge-m3
3. Store in ChromaDB

Chunking logic is handled by Claude Code directly, not by pre-written scripts.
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


class VectorIndexer:
    """Handle vector database indexing operations."""

    def __init__(self, db_path: str = "./vector_db", model_path: str = None):
        """
        Initialize indexer.

        Args:
            db_path: Path to ChromaDB database
            model_path: Path to embedding model (local or remote)
        """
        self.db_path = db_path
        self.model_path = model_path or get_model_path()
        self.model = None
        self.client = None
        self.collection = None

    def initialize_db(self):
        """Initialize or recreate vector database."""
        print(f"Loading embedding model ({self.model_path})...")
        self.model = SentenceTransformer(self.model_path)

        print(f"💾 Initializing vector database at: {self.db_path}")
        self.client = chromadb.PersistentClient(path=self.db_path)

        # Delete existing collection
        try:
            self.client.delete_collection("notes")
            print("   Deleted existing collection")
        except:
            pass

        # Create new collection
        self.collection = self.client.create_collection(
            name="notes",
            metadata={"hnsw:space": "cosine"}
        )
        print("   Created new collection")

    def index_chunks(self, chunks: List[Dict]) -> None:
        """
        Index chunks into vector database.

        Args:
            chunks: List of chunks conforming to chunk_schema.Chunk format
        """
        if not self.collection:
            raise RuntimeError("Database not initialized. Call initialize_db() first")

        print(f"🔄 Indexing {len(chunks)} chunks...")

        for i, chunk in enumerate(chunks):
            try:
                # Validate chunk has required fields
                if 'content' not in chunk or 'metadata' not in chunk:
                    print(f"  ⚠️  Skipping chunk {i}: missing content or metadata")
                    continue

                # Generate embedding
                embedding = self.model.encode(chunk['content']).tolist()

                # Prepare metadata (convert all to strings for ChromaDB)
                metadata = {}
                for key, value in chunk['metadata'].items():
                    metadata[key] = str(value) if value is not None else ""

                # Add to collection
                self.collection.add(
                    ids=[f"chunk_{i}"],
                    embeddings=[embedding],
                    documents=[chunk['content']],
                    metadatas=[metadata]
                )

                # Progress indicator
                if (i + 1) % 10 == 0:
                    print(f"  ✓ Indexed {i + 1}/{len(chunks)} chunks")

            except Exception as e:
                print(f"  ✗ Failed to index chunk {i}: {e}")

        print(f"\n✅ Successfully indexed {len(chunks)} chunks")
        print(f"   Database location: {os.path.abspath(self.db_path)}")


def index_chunks_to_db(chunks: List[Dict], db_path: str = "./vector_db") -> None:
    """
    Convenience function to index chunks.

    Args:
        chunks: List of chunks conforming to chunk_schema.Chunk
        db_path: Path to vector database
    """
    indexer = VectorIndexer(db_path=db_path)
    indexer.initialize_db()
    indexer.index_chunks(chunks)
