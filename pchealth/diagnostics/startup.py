"""
启动项诊断：启动项数量、待重启检测
"""

import os
import subprocess
from pathlib import Path
from typing import Any, Dict

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config


def _check_windows_startup() -> Dict[str, Any]:
    """读取 HKLM/HKCU Run 注册表键，统计启动项数量"""
    startup_count = 0
    try:
        # 读取注册表 Run 键
        for hive, key in [
            ("HKLM", "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run"),
            ("HKCU", "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run"),
        ]:
            reg_path = f'"{hive}:\\{key}"'
            result = subprocess.run(
                ["reg", "query", reg_path],
                capture_output=True, text=True, timeout=15
            )
            # 统计 REG_SZ / REG_EXPAND_SZ 条目
            for line in result.stdout.splitlines():
                if "REG_SZ" in line or "REG_EXPAND_SZ" in line:
                    startup_count += 1
    except Exception:
        pass
    return {"startup_count": startup_count}


def _check_linux_startup() -> Dict[str, Any]:
    """读取 autostart 目录统计启动项数量"""
    startup_count = 0
    autostart_dirs = [
        Path.home() / ".config" / "autostart",
        Path("/etc/xdg/autostart"),
    ]
    for d in autostart_dirs:
        try:
            if d.exists():
                startup_count += len(list(d.glob("*.desktop")))
        except Exception:
            pass
    return {"startup_count": startup_count}


def _check_pending_reboot_windows() -> bool:
    """检查 Windows 是否有待重启标志"""
    try:
        key = "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager"
        cmd = (
            f'if (Test-Path "{key}\\PendingFileRenameOperations") {{ '
            f'$val = Get-ItemProperty -Path "{key}" -Name "PendingFileRenameOperations" -ErrorAction SilentlyContinue; '
            f'if ($val.PendingFileRenameOperations) {{ "True" }} else {{ "False" }} '
            f'}} else {{ "False" }}'
        )
        result = subprocess.run(
            ["powershell", "-Command", cmd],
            capture_output=True, text=True, timeout=15
        )
        return "True" in result.stdout.strip()
    except Exception:
        return False


def _check_pending_reboot_linux() -> bool:
    """检查 Linux 是否有待重启标志（/var/run/reboot-required）"""
    return os.path.exists("/var/run/reboot-required")


def check_startup() -> Dict[str, Any]:
    """
    检查启动项数量和待重启状态。

    Returns:
        dict: {"status": ..., "message": ..., "details": {"startup_count": ..., "has_pending_reboot": ...}}
    """
    details: Dict[str, Any] = {
        "startup_count": 0,
        "has_pending_reboot": False,
    }

    try:
        if is_windows():
            startup_info = _check_windows_startup()
            details["startup_count"] = startup_info["startup_count"]
            details["has_pending_reboot"] = _check_pending_reboot_windows()
        elif is_linux():
            startup_info = _check_linux_startup()
            details["startup_count"] = startup_info["startup_count"]
            details["has_pending_reboot"] = _check_pending_reboot_linux()
    except Exception:
        pass

    # --- 判断状态 ---
    status = SEVERITY.GOOD
    messages = []

    if details["startup_count"] > 20:
        status = SEVERITY.WARN
        messages.append(f"启动项较多 ({details['startup_count']} 个)，可能影响开机速度")
    else:
        messages.append(f"启动项: {details['startup_count']} 个")

    if details["has_pending_reboot"]:
        if status != SEVERITY.WARN:
            status = SEVERITY.INFO
        messages.append("系统有待处理的重启操作")

    return {
        "status": status,
        "message": "；".join(messages),
        "details": details,
    }
