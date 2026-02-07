"""
Quiet ModelScope downloader utilities.

Why this exists:
- `modelscope.snapshot_download()` uses tqdm progress bars by default.
- In Claude Code / chat-based terminals, the tqdm output can become extremely long
  (slow network + many updates), which may bloat the conversation context.

This module provides a quiet wrapper that:
- disables tqdm progress display (by monkeypatching ModelScope's tqdm usage)
- redirects ModelScope stdout/stderr into a log file
"""

from __future__ import annotations

import argparse
import contextlib
import time
from pathlib import Path
from typing import Iterator, Optional


DEFAULT_MODEL_ID = "BAAI/bge-m3"
DEFAULT_CACHE_DIR = "./models/bge-m3"
DEFAULT_LOG_FILE = "./models/bge-m3-download.log"


class _QuietTqdm:
    def __init__(self, *args, **kwargs):
        pass

    def update(self, *args, **kwargs):
        pass

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


@contextlib.contextmanager
def quiet_modelscope_progress(enabled: bool = True) -> Iterator[None]:
    """
    Suppress ModelScope tqdm output by patching its internal `tqdm` symbols.

    Notes:
    - ModelScope imports `tqdm` into module globals (not via dependency injection),
      so passing flags is not enough; we patch the symbols instead.
    """
    if not enabled:
        yield
        return

    try:
        import modelscope.hub.callback as hub_callback
        import modelscope.utils.thread_utils as thread_utils
    except Exception:
        yield
        return

    original_callback_tqdm = getattr(hub_callback, "tqdm", None)
    original_thread_tqdm = getattr(thread_utils, "tqdm", None)

    try:
        if original_callback_tqdm is not None:
            hub_callback.tqdm = _QuietTqdm
        if original_thread_tqdm is not None:
            thread_utils.tqdm = _QuietTqdm
        yield
    finally:
        if original_callback_tqdm is not None:
            hub_callback.tqdm = original_callback_tqdm
        if original_thread_tqdm is not None:
            thread_utils.tqdm = original_thread_tqdm


def snapshot_download_quiet(
    model_id: str,
    *,
    cache_dir: str | Path,
    log_file: str | Path = DEFAULT_LOG_FILE,
    max_workers: Optional[int] = 4,
    quiet_progress: bool = True,
) -> str:
    """
    Download a ModelScope model snapshot with minimal terminal output.

    - tqdm progress is suppressed (unless quiet_progress=False)
    - ModelScope stdout/stderr is redirected to `log_file`
    """
    cache_dir_path = Path(cache_dir)
    log_file_path = Path(log_file)
    cache_dir_path.mkdir(parents=True, exist_ok=True)
    log_file_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        from modelscope import snapshot_download
    except Exception as exc:
        raise RuntimeError(
            "未找到 modelscope 包。请先安装依赖：\n"
            "  ./venv/Scripts/pip install -r .claude/skills/soul-scribe/scripts/requirements.txt\n"
        ) from exc

    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(log_file_path, "a", encoding="utf-8") as log_fp:
        log_fp.write(f"[{ts}] snapshot_download({model_id}) cache_dir={cache_dir_path}\n")
        log_fp.flush()

        with contextlib.redirect_stdout(log_fp), contextlib.redirect_stderr(log_fp):
            with quiet_modelscope_progress(enabled=quiet_progress):
                return snapshot_download(
                    model_id,
                    cache_dir=str(cache_dir_path),
                    max_workers=max_workers,
                )


def download_bge_m3(
    *,
    cache_dir: str | Path = DEFAULT_CACHE_DIR,
    log_file: str | Path = DEFAULT_LOG_FILE,
    max_workers: Optional[int] = 4,
    quiet_progress: bool = True,
    verbose: bool = False,
) -> str:
    if verbose:
        print(f"开始下载/检查模型：{DEFAULT_MODEL_ID}")
        print(f"目标目录：{cache_dir}")
        print(f"下载日志：{log_file}")
        print("提示：为避免刷屏，这个命令会尽量静默；终端长时间无输出属正常。")

    return snapshot_download_quiet(
        DEFAULT_MODEL_ID,
        cache_dir=cache_dir,
        log_file=log_file,
        max_workers=max_workers,
        quiet_progress=quiet_progress,
    )


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Quiet downloader for BAAI/bge-m3 via ModelScope.")
    parser.add_argument("--model-id", default=DEFAULT_MODEL_ID)
    parser.add_argument("--cache-dir", default=DEFAULT_CACHE_DIR)
    parser.add_argument("--log-file", default=DEFAULT_LOG_FILE)
    parser.add_argument("--max-workers", type=int, default=4)
    parser.add_argument(
        "--show-progress",
        action="store_true",
        help="Show tqdm progress (may spam output in chat terminals).",
    )
    args = parser.parse_args(argv)

    print(f"Downloading {args.model_id} via ModelScope (quiet={not args.show_progress}) ...")
    print(f"Log: {args.log_file}")

    try:
        snapshot_download_quiet(
            args.model_id,
            cache_dir=args.cache_dir,
            log_file=args.log_file,
            max_workers=args.max_workers,
            quiet_progress=not args.show_progress,
        )
    except Exception as exc:
        raise RuntimeError(f"ModelScope 下载失败：{exc}\n请查看日志：{args.log_file}") from exc

    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

