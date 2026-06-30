"""
扫描缓存目录。

覆盖范围:
- Windows: %LOCALAPPDATA% 下各应用 Cache 目录, Chrome/Edge 缓存, npm 缓存, pip 缓存
- Linux: ~/.cache/, ~/.npm/, ~/.local/share/Trash/
"""

import os
from pathlib import Path
from typing import Any, Dict, List

from pchealth.config import get_config
from pchealth.constants import is_linux, is_windows


def _get_cache_dirs() -> List[Path]:
    """收集当前平台的缓存目录路径列表。"""
    dirs: List[Path] = []
    home = Path.home()

    if is_windows():
        localappdata = os.environ.get("LOCALAPPDATA", "")
        if localappdata:
            local = Path(localappdata)
            # 扫描常见应用 Cache 子目录
            for app in ["Google", "Microsoft", "Mozilla", "Spotify", "Slack", "Discord"]:
                app_dir = local / app
                if app_dir.exists():
                    for sub in app_dir.rglob("Cache"):
                        if sub.is_dir():
                            dirs.append(sub)
            # Chrome / Edge 缓存
            for browser in ["Google/Chrome/User Data", "Microsoft/Edge/User Data"]:
                browser_root = local / browser
                if browser_root.exists():
                    for profile in browser_root.iterdir():
                        cache = profile / "Cache"
                        if cache.is_dir():
                            dirs.append(cache)
        # npm 缓存
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            npm_cache = Path(appdata) / "npm-cache"
            if npm_cache.exists():
                dirs.append(npm_cache)
        # pip 缓存
        pip_cache = home / "AppData" / "Local" / "pip" / "cache"
        if pip_cache.exists():
            dirs.append(pip_cache)

    elif is_linux():
        candidates = [
            home / ".cache",
            home / ".npm",
            home / ".local" / "share" / "Trash",
        ]
        for d in candidates:
            if d.exists():
                dirs.append(d)

    return dirs


def _scan_dir(root: Path) -> List[Dict[str, Any]]:
    """递归扫描单个缓存目录的所有文件。"""
    files: List[Dict[str, Any]] = []
    if not root.exists():
        return files

    try:
        for entry in root.rglob("*"):
            if not entry.is_file():
                continue
            try:
                stat = entry.stat()
                files.append({
                    "path": str(entry.resolve()),
                    "size_bytes": stat.st_size,
                    "modified": entry.stat().st_mtime,  # 下面统一转换
                    "safe_to_delete": True,  # 缓存文件通常可安全删除
                })
            except (OSError, PermissionError):
                continue
    except (OSError, PermissionError):
        pass

    # 转换时间戳为 ISO 格式
    from datetime import datetime, timezone

    for f in files:
        mtime = datetime.fromtimestamp(f["modified"], tz=timezone.utc)
        f["modified"] = mtime.isoformat()

    return files


def scan_cache_files() -> Dict[str, Any]:
    """扫描所有缓存目录，返回扫描结果字典。"""
    cache_dirs = _get_cache_dirs()
    all_files: List[Dict[str, Any]] = []

    for d in cache_dirs:
        try:
            all_files.extend(_scan_dir(d))
        except Exception:
            continue

    total_size = sum(f["size_bytes"] for f in all_files)
    return {
        "category": "cache",
        "files": all_files,
        "total_size_bytes": total_size,
        "total_count": len(all_files),
    }
