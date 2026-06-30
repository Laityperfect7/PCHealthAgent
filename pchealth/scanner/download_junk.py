"""
扫描下载目录中的垃圾文件。

覆盖范围:
- 所有平台: ~/Downloads/

标记规则:
- 大于 100MB 的安装包 (.exe/.msi/.dmg/.deb/.rpm/.iso/.zip) 标记为可疑
- 修改日期超过 30 天的文件标记为旧文件
- safe_to_delete 全部标记为 False，需要用户手动审核
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from pchealth.config import get_config

# 常见的安装包/大文件扩展名
INSTALLER_EXTENSIONS = {
    ".exe", ".msi", ".dmg", ".deb", ".rpm", ".iso",
    ".zip", ".tar.gz", ".tar.xz", ".7z", ".rar", ".AppImage",
}

# 超过此大小的安装包会被标记 (字节)
INSTALLER_SIZE_THRESHOLD = 100 * 1024 * 1024  # 100 MB
# 超过此天数认为文件是旧文件
OLD_FILE_AGE_DAYS = 30


def _get_download_dir() -> Path:
    """获取当前用户的下载目录路径。"""
    return Path.home() / "Downloads"


def _is_installer(filepath: Path) -> bool:
    """判断文件是否为安装包类型。"""
    name_lower = filepath.name.lower()
    for ext in INSTALLER_EXTENSIONS:
        if name_lower.endswith(ext):
            return True
    return False


def scan_download_junk() -> Dict[str, Any]:
    """扫描下载目录中的垃圾/旧文件，返回扫描结果字典。"""
    download_dir = _get_download_dir()
    files: List[Dict[str, Any]] = []

    if not download_dir.exists():
        return {
            "category": "downloads",
            "files": files,
            "total_size_bytes": 0,
            "total_count": 0,
        }

    now = datetime.now(timezone.utc)
    cutoff_old = now - timedelta(days=OLD_FILE_AGE_DAYS)

    try:
        for entry in download_dir.iterdir():
            if not entry.is_file():
                continue
            try:
                stat = entry.stat()
                size = stat.st_size
                mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)

                # 判断是否值得标记
                is_installer_pkg = _is_installer(entry) and size >= INSTALLER_SIZE_THRESHOLD
                is_old = mtime < cutoff_old
                is_large_any = size >= INSTALLER_SIZE_THRESHOLD

                if is_installer_pkg or is_old or is_large_any:
                    files.append({
                        "path": str(entry.resolve()),
                        "size_bytes": size,
                        "modified": mtime.isoformat(),
                        "safe_to_delete": False,  # 下载文件需要用户手动审核
                    })
            except (OSError, PermissionError):
                continue
    except (OSError, PermissionError):
        pass

    total_size = sum(f["size_bytes"] for f in files)
    return {
        "category": "downloads",
        "files": files,
        "total_size_bytes": total_size,
        "total_count": len(files),
    }
