"""
扫描回收站/垃圾箱。

覆盖范围:
- Windows: C:\\$Recycle.Bin 下各用户 SID 子目录
- Linux: ~/.local/share/Trash/files/

所有文件标记为 safe_to_delete = True。
"""

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from pchealth.config import get_config
from pchealth.constants import is_linux, is_windows


def _get_recycle_dirs() -> List[Path]:
    """收集当前平台的回收站路径列表。"""
    dirs: List[Path] = []

    if is_windows():
        # C:\$Recycle.Bin 下每个用户 SID 拥有一个子目录
        recycle_root = Path("C:/$Recycle.Bin")
        if recycle_root.exists():
            try:
                for sub in recycle_root.iterdir():
                    if sub.is_dir():
                        dirs.append(sub)
            except PermissionError:
                pass
        # 备用：直接添加根目录
        if not dirs and recycle_root.exists():
            dirs.append(recycle_root)

    elif is_linux():
        trash_files = Path.home() / ".local" / "share" / "Trash" / "files"
        if trash_files.exists():
            dirs.append(trash_files)
        # 部分发行版也可能使用此路径
        trash_alt = Path.home() / ".trash"
        if trash_alt.exists():
            dirs.append(trash_alt)

    return dirs


def _scan_recycle_dir(root: Path) -> List[Dict[str, Any]]:
    """递归扫描单个回收站目录。"""
    files: List[Dict[str, Any]] = []
    if not root.exists():
        return files

    try:
        for entry in root.rglob("*"):
            if not entry.is_file():
                continue
            try:
                stat = entry.stat()
                mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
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


def scan_recycle_bin() -> Dict[str, Any]:
    """扫描回收站中的所有文件，返回扫描结果字典。"""
    recycle_dirs = _get_recycle_dirs()
    all_files: List[Dict[str, Any]] = []

    for d in recycle_dirs:
        try:
            all_files.extend(_scan_recycle_dir(d))
        except Exception:
            continue

    total_size = sum(f["size_bytes"] for f in all_files)
    return {
        "category": "recycle",
        "files": all_files,
        "total_size_bytes": total_size,
        "total_count": len(all_files),
    }
