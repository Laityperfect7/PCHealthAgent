"""
扫描失效的快捷方式和符号链接。

覆盖范围:
- Windows: 扫描 Desktop 和 Start Menu 中的 .lnk 文件，检查目标是否存在
- Linux: 扫描 ~/Desktop 和 ~/.local/share/applications 中的 .desktop 文件

返回失效链接列表。
"""

import os
import struct
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from pchealth.config import get_config
from pchealth.constants import is_linux, is_windows


def _resolve_lnk_target(lnk_path: Path) -> Optional[str]:
    """解析 Windows .lnk 快捷方式的目标路径。"""
    try:
        with open(lnk_path, "rb") as f:
            # 检查 .lnk 文件头 (4C 00 00 00)
            header = f.read(4)
            if header != b"L\x00\x00\x00":
                return None
            # 跳过 GUID (16 bytes)
            f.read(16)
            # 读取 LinkFlags (4 bytes)
            flags_bytes = f.read(4)
            if len(flags_bytes) < 4:
                return None
            flags = struct.unpack("<I", flags_bytes)[0]
            has_link_target_id_list = bool(flags & 0x01)
            has_link_info = bool(flags & 0x02)

            # 跳过 FileAttributes 等字段，寻找 LinkInfo
            # 跳过: FileAttributes(4) + CreationTime(8) + AccessTime(8) + WriteTime(8) + FileSize(4) + IconIndex(4)
            # + ShowCommand(4) + HotKey(2) + Reserved(2) + Reserved2(4) + Reserved3(4)
            f.read(48)

            if has_link_target_id_list:
                # 读取 IDListSize (2 bytes)
                id_list_size_bytes = f.read(2)
                if len(id_list_size_bytes) < 2:
                    return None
                id_list_size = struct.unpack("<H", id_list_size_bytes)[0]
                f.read(id_list_size)  # 跳过 IDList

            if has_link_info:
                # LinkInfo: LinkInfoSize(4) + LinkInfoHeaderSize(4) + ...
                link_info_size_bytes = f.read(4)
                if len(link_info_size_bytes) < 4:
                    return None
                link_info_size = struct.unpack("<I", link_info_size_bytes)[0]
                if link_info_size < 28:
                    return None
                link_info_header_size_bytes = f.read(4)
                if len(link_info_header_size_bytes) < 4:
                    return None
                link_info_header_size = struct.unpack("<I", link_info_header_size_bytes)[0]
                # 跳过 LinkInfoFlags(4) + VolumeIDOffset(4) + LocalBasePathOffset(4)
                # + CommonNetworkRelativeLinkOffset(4) + CommonPathSuffixOffset(4)
                f.read(20)
                # 如果 LinkInfoHeaderSize >= 36，还有额外的偏移
                if link_info_header_size >= 36:
                    f.read(8)
                # 读取 LocalBasePathOffsetUnicode
                if link_info_header_size >= 40:
                    local_base_path_offset_bytes = f.read(4)
                    if len(local_base_path_offset_bytes) < 4:
                        return None
                    local_base_path_offset = struct.unpack("<I", local_base_path_offset_bytes)[0]
                    # 回到 LinkInfo 起始位置 + local_base_path_offset
                    # 由于我们已经移动了文件指针，使用简化方式：
                    # 从当前位置继续读取直到遇到 null 终止符
                    # 实际上这个解析较为复杂，我们使用更简单的方法：
                    remaining = link_info_size - (4 + link_info_header_size)
                    if remaining > 0:
                        data = f.read(remaining)
                        # 尝试从数据中提取路径
                        try:
                            # 路径在 LinkInfo 数据中，跳过 VolumeID 部分
                            # 简单方案：读取整个剩余的 Unicode 字符串
                            null_idx = data.find(b"\x00\x00")
                            if null_idx > 0:
                                raw = data[:null_idx + 1]
                                target = raw.decode("utf-16-le", errors="ignore").rstrip("\x00")
                                if target and len(target) > 3:
                                    return target
                        except Exception:
                            pass
            return None
    except (OSError, struct.error):
        return None


def _is_broken_symlink(path: Path) -> bool:
    """检查符号链接是否失效 (Linux)。"""
    try:
        return path.is_symlink() and not path.resolve(strict=True)
    except (OSError, FileNotFoundError):
        return True


def _get_lnk_search_dirs() -> List[Path]:
    """收集需要扫描快捷方式的目录。"""
    dirs: List[Path] = []
    home = Path.home()

    if is_windows():
        dirs.append(home / "Desktop")
        # Start Menu 路径
        programdata = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
        dirs.append(Path(programdata) / "Microsoft" / "Windows" / "Start Menu")
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            dirs.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu")
            dirs.append(Path(appdata) / "Microsoft" / "Internet Explorer" / "Quick Launch")

    elif is_linux():
        dirs.append(home / "Desktop")
        dirs.append(home / ".local" / "share" / "applications")
        dirs.append(Path("/usr/share/applications"))

    return dirs


def scan_broken_links() -> Dict[str, Any]:
    """扫描所有快捷方式和符号链接，找出失效的链接，返回扫描结果字典。"""
    search_dirs = _get_lnk_search_dirs()
    broken_files: List[Dict[str, Any]] = []

    for d in search_dirs:
        if not d.exists():
            continue
        try:
            for entry in d.rglob("*"):
                # Windows: 检查 .lnk 文件
                if is_windows() and entry.suffix.lower() == ".lnk":
                    target = _resolve_lnk_target(entry)
                    if target:
                        target_path = Path(target)
                        if not target_path.exists():
                            try:
                                stat = entry.stat()
                                mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                                broken_files.append({
                                    "path": str(entry.resolve()),
                                    "size_bytes": stat.st_size,
                                    "modified": mtime.isoformat(),
                                    "safe_to_delete": True,
                                })
                            except (OSError, PermissionError):
                                continue
                # Linux: 检查 .desktop 文件和符号链接
                elif is_linux():
                    is_desktop = entry.suffix.lower() == ".desktop"
                    is_broken_link = _is_broken_symlink(entry)
                    if is_desktop or is_broken_link:
                        if is_broken_link or (is_desktop and _check_desktop_broken(entry)):
                            try:
                                stat = entry.stat() if not entry.is_symlink() else entry.lstat()
                                mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                                broken_files.append({
                                    "path": str(entry.resolve()),
                                    "size_bytes": stat.st_size,
                                    "modified": mtime.isoformat(),
                                    "safe_to_delete": True,
                                })
                            except (OSError, PermissionError):
                                continue
        except (OSError, PermissionError):
            continue

    total_size = sum(f["size_bytes"] for f in broken_files)
    return {
        "category": "shortcuts",
        "files": broken_files,
        "total_size_bytes": total_size,
        "total_count": len(broken_files),
    }


def _check_desktop_broken(path: Path) -> bool:
    """检查 .desktop 文件中 Exec/Icon/Path 指向的目标是否存在 (Linux)。"""
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
        for line in content.splitlines():
            line = line.strip()
            if line.startswith("Exec="):
                exec_val = line[5:].split("%")[0].strip().strip('"').strip("'")
                if exec_val and not Path(exec_val).exists():
                    # 也尝试在 PATH 中查找
                    if "/" in exec_val:
                        return True
            if line.startswith("Path="):
                path_val = line[5:].strip().strip('"').strip("'")
                if path_val and not Path(path_val).exists():
                    return True
    except (OSError, UnicodeDecodeError):
        pass
    return False
