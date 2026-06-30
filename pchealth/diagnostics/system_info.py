"""
系统信息诊断：OS 信息、内存、CPU
"""

import platform
import sys
from typing import Any, Dict

import psutil

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config


def get_system_info() -> Dict[str, Any]:
    """
    获取系统基本信息（OS、内存、CPU）。

    Returns:
        dict: {"status": ..., "message": ..., "details": {"os": ..., "uptime_hours": ..., "memory": {...}, "cpu": {...}}}
    """
    details: Dict[str, Any] = {}

    # --- OS 信息 ---
    if is_windows():
        try:
            ver = sys.getwindowsversion()
            edition = ""
            try:
                # 尝试获取 Windows 版本名称
                import subprocess
                result = subprocess.run(
                    ["powershell", "-Command", "(Get-ComputerInfo).WindowsProductName"],
                    capture_output=True, text=True, timeout=15
                )
                edition = result.stdout.strip()
            except Exception:
                edition = ""
            if edition:
                details["os"] = f"{edition} (build {ver.build})"
            else:
                details["os"] = f"Windows {ver.major} (build {ver.build})"
        except Exception:
            details["os"] = platform.platform()
    elif is_linux():
        try:
            import distro
            details["os"] = f"{distro.name(pretty=True)} {distro.version(pretty=True)}"
        except ImportError:
            details["os"] = platform.platform()
        except Exception:
            details["os"] = platform.platform()
    else:
        details["os"] = platform.platform()

    # --- 开机时长 ---
    try:
        boot_time = psutil.boot_time()
        import time
        uptime_seconds = time.time() - boot_time
        details["uptime_hours"] = round(uptime_seconds / 3600, 1)
    except Exception:
        details["uptime_hours"] = None

    # --- 内存信息 ---
    try:
        mem = psutil.virtual_memory()
        details["memory"] = {
            "total_gb": round(mem.total / (1024 ** 3), 1),
            "used_gb": round(mem.used / (1024 ** 3), 1),
            "available_gb": round(mem.available / (1024 ** 3), 1),
            "percent": round(mem.percent, 1),
        }
    except Exception:
        details["memory"] = {"total_gb": None, "used_gb": None, "available_gb": None, "percent": None}

    # --- CPU 信息 ---
    try:
        cpu_percent = psutil.cpu_percent(interval=1)
        details["cpu"] = {
            "model": platform.processor() or "未知",
            "physical_cores": psutil.cpu_count(logical=False),
            "logical_processors": psutil.cpu_count(logical=True),
            "current_percent": round(cpu_percent, 1),
        }
    except Exception:
        details["cpu"] = {"model": "未知", "physical_cores": None, "logical_processors": None, "current_percent": None}

    # --- 判断状态 ---
    mem_warn = get_config("thresholds.memory_percent_warn", 80)
    cpu_warn = get_config("thresholds.cpu_percent_warn", 80)

    status = SEVERITY.GOOD
    messages = []

    if details["memory"].get("percent") and details["memory"]["percent"] >= mem_warn:
        status = SEVERITY.WARN
        messages.append(f"内存使用率偏高 ({details['memory']['percent']}%)")

    if details["cpu"].get("current_percent") and details["cpu"]["current_percent"] >= cpu_warn:
        if status != SEVERITY.ERROR:
            status = SEVERITY.WARN
        messages.append(f"CPU 使用率偏高 ({details['cpu']['current_percent']}%)")

    if not messages:
        messages.append("系统资源正常")

    return {
        "status": status,
        "message": "；".join(messages),
        "details": details,
    }
