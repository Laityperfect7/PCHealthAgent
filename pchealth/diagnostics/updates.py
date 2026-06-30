"""
系统更新诊断：最近更新状态、待处理更新数量
"""

import re
import subprocess
from datetime import datetime
from typing import Any, Dict, List, Optional

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config


def _check_updates_windows() -> Dict[str, Any]:
    """通过 wmic qfe 获取 Windows 最近更新"""
    recent_updates: List[Dict[str, str]] = []
    last_update_date: Optional[str] = None
    try:
        result = subprocess.run(
            ["wmic", "qfe", "get", "HotFixID,InstalledOn", "/format:csv"],
            capture_output=True, text=True, timeout=30
        )
        lines = [l.strip() for l in result.stdout.splitlines() if l.strip()]
        if len(lines) > 1:
            for line in lines[1:]:  # 跳过 header
                parts = line.split(",")
                if len(parts) >= 4:
                    hotfix_id = parts[1].strip()
                    install_date = parts[2].strip()
                    if hotfix_id and install_date:
                        recent_updates.append({
                            "id": hotfix_id,
                            "installed_on": install_date,
                        })
            if recent_updates:
                # 排序找最近日期
                recent_updates.sort(key=lambda x: x["installed_on"], reverse=True)
                last_update_date = recent_updates[0]["installed_on"]
    except Exception:
        pass

    # 限制返回数量
    return {
        "recent_updates": recent_updates[:20],
        "last_update_date": last_update_date,
        "pending_updates_count": None,  # Windows 需要 COM 接口，返回 None
    }


def _check_updates_linux() -> Dict[str, Any]:
    """检查 Linux 包管理器可用更新数量"""
    recent_updates: List[Dict[str, str]] = []
    pending_count: Optional[int] = None
    last_update_date: Optional[str] = None

    # 检测包管理器并获取待更新数量
    # apt (Debian/Ubuntu)
    try:
        subprocess.run(["which", "apt"], capture_output=True, timeout=5, check=True)
        # 先 update 缓存会太慢，用 list --upgradable
        result = subprocess.run(
            ["apt", "list", "--upgradable", "2>/dev/null"],
            shell=True, capture_output=True, text=True, timeout=30
        )
        lines = [l for l in result.stdout.splitlines() if "/" in l and not l.startswith("Listing")]
        pending_count = len(lines)
    except Exception:
        pass

    # dnf (Fedora)
    if pending_count is None:
        try:
            subprocess.run(["which", "dnf"], capture_output=True, timeout=5, check=True)
            result = subprocess.run(
                ["dnf", "check-update", "-q"],
                capture_output=True, text=True, timeout=60
            )
            # dnf check-update 返回 100 表示有更新
            if result.returncode == 100:
                lcount = len([l for l in result.stdout.splitlines() if l.strip() and not l.strip().startswith("Obsoleting")])
                pending_count = lcount
            elif result.returncode == 0:
                pending_count = 0
        except Exception:
            pass

    # pacman (Arch)
    if pending_count is None:
        try:
            subprocess.run(["which", "pacman"], capture_output=True, timeout=5, check=True)
            result = subprocess.run(
                ["checkupdates"], capture_output=True, text=True, timeout=30
            )
            pending_count = len([l for l in result.stdout.splitlines() if l.strip()])
        except Exception:
            pass

    return {
        "recent_updates": recent_updates,
        "last_update_date": last_update_date,
        "pending_updates_count": pending_count,
    }


def check_updates() -> Dict[str, Any]:
    """
    检查系统更新状态（最近更新、待处理更新数量）。

    Returns:
        dict: {"status": ..., "message": ..., "details": {"recent_updates": ..., "pending_updates_count": ..., "last_update_date": ...}}
    """
    details: Dict[str, Any] = {
        "recent_updates": [],
        "pending_updates_count": None,
        "last_update_date": None,
    }

    try:
        if is_windows():
            details.update(_check_updates_windows())
        elif is_linux():
            details.update(_check_updates_linux())
    except Exception:
        pass

    # --- 判断状态 ---
    status = SEVERITY.GOOD
    messages = []

    if details.get("last_update_date"):
        messages.append(f"最近更新: {details['last_update_date']}")
    else:
        messages.append("未检测到最近更新信息")

    pending = details.get("pending_updates_count")
    if pending is not None:
        if pending > 50:
            status = SEVERITY.WARN
            messages.append(f"待处理更新较多 ({pending} 个)")
        elif pending > 0:
            messages.append(f"待处理更新: {pending} 个")
        else:
            messages.append("系统已是最新")

    # Windows 下 pending 为 None 时不强求
    if pending is None and is_windows():
        messages.append("未获取到待处理更新数量（需要 COM 接口）")

    return {
        "status": status,
        "message": "；".join(messages),
        "details": details,
    }
