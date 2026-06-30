"""
扫描过大的日志文件。

覆盖范围:
- Windows: C:\\Windows\\Logs, %PROGRAMDATA%\\*.log, C:\\Windows\\System32\\winevt\\Logs\\
- Linux: /var/log/

筛选大于 min_file_size_mb 的 .log/.etl 文件，不标记系统当前正在写入的日志。
"""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from pchealth.config import get_config
from pchealth.constants import is_linux, is_windows

LOG_EXTENSIONS = {".log", ".etl", ".evt", ".evtx"}


def _get_log_dirs() -> List[Path]:
    """收集当前平台的日志文件目录路径。"""
    dirs: List[Path] = []

    if is_windows():
        system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
        dirs.append(system_root / "Logs")
        dirs.append(system_root / "System32" / "winevt" / "Logs")
        programdata = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
        dirs.append(Path(programdata))

    elif is_linux():
        dirs.append(Path("/var/log"))

    return dirs


def _scan_log_dir(root: Path, min_size_bytes: int) -> List[Dict[str, Any]]:
    """递归扫描目录中的大日志文件，跳过正在写入的文件。"""
    files: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    # 最近 5 分钟内修改过的日志视为"正在写入"，不标记为安全删除
    recent_threshold = now - timedelta(minutes=5)

    if not root.exists():
        return files

    try:
        # 对大型目录 (如 winevt/Logs) 限制深度，提高性能
        for entry in root.rglob("*"):
            if not entry.is_file():
                continue
            ext = entry.suffix.lower()
            if ext not in LOG_EXTENSIONS and entry.name.find(".log") == -1:
                continue
            try:
                stat = entry.stat()
                if stat.st_size < min_size_bytes:
                    continue
                mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                # 最近修改的日志可能正在写入，不标记为安全删除
                is_active = mtime > recent_threshold
                files.append({
                    "path": str(entry.resolve()),
                    "size_bytes": stat.st_size,
                    "modified": mtime.isoformat(),
                    "safe_to_delete": not is_active,
                })
            except (OSError, PermissionError):
                continue
    except (OSError, PermissionError):
        pass

    return files


def scan_log_files() -> Dict[str, Any]:
    """扫描所有日志目录中过大的日志文件，返回扫描结果字典。"""
    min_file_size_mb: int = get_config("junk.min_file_size_mb", 1)
    min_size_bytes = min_file_size_mb * 1024 * 1024

    log_dirs = _get_log_dirs()
    all_files: List[Dict[str, Any]] = []

    for d in log_dirs:
        try:
            all_files.extend(_scan_log_dir(d, min_size_bytes))
        except Exception:
            continue

    total_size = sum(f["size_bytes"] for f in all_files)
    return {
        "category": "logs",
        "files": all_files,
        "total_size_bytes": total_size,
        "total_count": len(all_files),
    }
