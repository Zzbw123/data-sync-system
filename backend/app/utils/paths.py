"""Path validation helpers with teammate-readable messages."""

from __future__ import annotations

from pathlib import Path


SUPPORTED_TABLE_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def resolve_existing_file(file_path: str | Path) -> Path:
    """Resolve a file path and fail with a readable Chinese message."""

    candidate = Path(file_path).expanduser()
    if not candidate.exists():
        raise FileNotFoundError(f"找不到文件：{candidate}")
    if not candidate.is_file():
        raise IsADirectoryError(f"这里需要文件路径，但收到的是目录：{candidate}")
    return candidate.resolve()


def resolve_existing_directory(directory: str | Path) -> Path:
    """Resolve a directory path and fail with a readable Chinese message."""

    candidate = Path(directory).expanduser()
    if not candidate.exists():
        raise FileNotFoundError(f"找不到目录：{candidate}")
    if not candidate.is_dir():
        raise NotADirectoryError(f"这里需要目录路径，但收到的是文件：{candidate}")
    return candidate.resolve()


def ensure_supported_table_file(file_path: Path) -> None:
    """Ensure the file can be read by the first-version pandas flow."""

    if file_path.suffix.lower() not in SUPPORTED_TABLE_EXTENSIONS:
        supported = "、".join(sorted(SUPPORTED_TABLE_EXTENSIONS))
        raise ValueError(f"暂不支持这个数据文件类型：{file_path.suffix or '无扩展名'}。支持：{supported}")

