"""
扫描旧系统更新缓存。

覆盖范围:
- Windows: C:\\Windows\\SoftwareDistribution\\Download, C:\\Windows\\Installer\\$PatchCache$
- Linux: /var/cache/apt/archives/, /var/cache/dnf/, /var/cache/pacman/pkg/

标记修改日期超过 30 天的文件。
"""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from pchealth.config import get_config
from pchealth.constants import is_linux, is_windows

# 旧更新文件的年龄阈值 (天)
OLD_UPDATE_AGE_DAYS = 30


def _get_update_dirs() -> List[Path]:
    """收集当前平台的更新缓存目录路径。"""
    dirs: List[Path] = []

    if is_windows():
        system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
        dirs.append(system_root / "SoftwareDistribution" / "Download")
        dirs.append(system_root / "Installer" / "$PatchCache$")

    elif is_linux():
        candidates = [
            Path("/var/cache/apt/archives"),
            Path("/var/cache/dnf"),
            Path("/var/cache/pacman/pkg"),
            Path("/var/cache/zypp/packages"),  # openSUSE
        ]
        for d in candidates:
            if d.exists():
                dirs.append(d)

    return dirs


def _scan_update_dir(root: Path, min_age_days: int) -> List[Dict[str, Any]]:
    """递归扫描单个更新缓存目录中超过指定天数的文件。"""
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
                files.append({
                    "path": str(entry.resolve()),
                    "size_bytes": stat.st_size,
                    "modified": mtime.isoformat(),
                    "safe_to_delete": True,
                })
            except (OSError, PermissionError):
                continue
    except (OSError, PermissionError):
        pass

    return files


def scan_old_updates() -> Dict[str, Any]:
    """扫描所有旧更新缓存目录，返回扫描结果字典。"""
    update_dirs = _get_update_dirs()
    all_files: List[Dict[str, Any]] = []

    for d in update_dirs:
        try:
            all_files.extend(_scan_update_dir(d, OLD_UPDATE_AGE_DAYS))
        except Exception:
            continue

    total_size = sum(f["size_bytes"] for f in all_files)
    return {
        "category": "updates",
        "files": all_files,
        "total_size_bytes": total_size,
        "total_count": len(all_files),
    }
