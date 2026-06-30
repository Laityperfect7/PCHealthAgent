"""
扫描临时文件目录。

覆盖范围:
- Windows: %TEMP%, C:\\Windows\\Temp
- Linux: /tmp, /var/tmp

按 min_file_age_days 筛选过期文件，对 .tmp/.old/.bak 自动标记为可安全删除。
"""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from pchealth.config import get_config
from pchealth.constants import is_linux, is_windows

# 默认认为可安全删除的临时文件扩展名
SAFE_TEMP_EXTENSIONS = {".tmp", ".old", ".bak", ".temp", ".swp", ".swo"}


def _get_temp_dirs() -> List[Path]:
    """根据当前平台收集所有临时文件目录路径。"""
    dirs: List[Path] = []
    if is_windows():
        temp = os.environ.get("TEMP") or os.environ.get("TMP")
        if temp:
            dirs.append(Path(temp))
        system_temp = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Temp"
        dirs.append(system_temp)
    elif is_linux():
        dirs.append(Path("/tmp"))
        dirs.append(Path("/var/tmp"))
    return dirs


def _scan_dir(root: Path, min_age_days: int) -> List[Dict[str, Any]]:
    """递归扫描单个目录，返回符合条件的文件列表。"""
    files: List[Dict[str, Any]] = []
    cutoff = datetime.now(timezone.utc) - timedelta(days=min_age_days)

    if not root.exists():
        return files

    try:
        for entry in root.rglob("*"):
            if not entry.is_file():
                continue
            try:
                stat = entry.stat()
                mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                if mtime > cutoff:
                    continue
                ext = entry.suffix.lower()
                files.append({
                    "path": str(entry.resolve()),
                    "size_bytes": stat.st_size,
                    "modified": mtime.isoformat(),
                    "safe_to_delete": ext in SAFE_TEMP_EXTENSIONS,
                })
            except (OSError, PermissionError):
                continue
    except (OSError, PermissionError):
        pass

    return files


def scan_temp_files() -> Dict[str, Any]:
    """扫描所有临时文件目录，返回扫描结果字典。"""
    min_age_days: int = get_config("junk.min_file_age_days", 7)
    temp_dirs = _get_temp_dirs()
    all_files: List[Dict[str, Any]] = []

    for d in temp_dirs:
        try:
            all_files.extend(_scan_dir(d, min_age_days))
        except Exception:
            continue

    total_size = sum(f["size_bytes"] for f in all_files)
    return {
        "category": "temp",
        "files": all_files,
        "total_size_bytes": total_size,
        "total_count": len(all_files),
    }
