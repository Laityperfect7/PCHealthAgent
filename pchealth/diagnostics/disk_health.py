"""
磁盘健康诊断：SMART 状态、分区使用情况
"""

import subprocess
from typing import Any, Dict, List

import psutil

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config


def _get_smart_status_windows() -> str:
    """通过 wmic 获取物理磁盘 SMART 状态"""
    try:
        result = subprocess.run(
            ["wmic", "diskdrive", "get", "Status", "/format:list"],
            capture_output=True, text=True, timeout=30
        )
        statuses = [line.split("=")[-1].strip() for line in result.stdout.splitlines() if "Status=" in line]
        if all(s == "OK" for s in statuses):
            return "所有磁盘 SMART 状态正常"
        elif any(s == "Pred Fail" for s in statuses):
            return "存在磁盘 SMART 预警（Pred Fail）"
        else:
            return f"磁盘 SMART 状态: {', '.join(statuses)}"
    except Exception:
        return "无法获取 SMART 状态"


def _get_smart_status_linux() -> str:
    """通过 smartctl 获取物理磁盘 SMART 状态"""
    try:
        result = subprocess.run(
            ["smartctl", "--scan"], capture_output=True, text=True, timeout=15
        )
        if result.returncode != 0 or not result.stdout.strip():
            return "smartctl 不可用或未检测到磁盘"
        # 取第一个磁盘做快速检查
        first_disk = result.stdout.splitlines()[0].split()[0]
        result2 = subprocess.run(
            ["smartctl", "-H", first_disk], capture_output=True, text=True, timeout=15
        )
        if "PASSED" in result2.stdout:
            return "磁盘 SMART 状态正常"
        elif "FAILED" in result2.stdout:
            return "磁盘 SMART 报告故障"
        else:
            return "SMART 状态未知"
    except FileNotFoundError:
        return "未安装 smartctl"
    except Exception as e:
        return f"SMART 检查失败: {e}"


def check_disk_health() -> Dict[str, Any]:
    """
    检查磁盘健康状态（SMART + 分区使用率）。

    Returns:
        dict: {"status": ..., "message": ..., "details": {"smart": ..., "partitions": [...]}}
    """
    details: Dict[str, Any] = {}

    # --- SMART 状态 ---
    try:
        if is_windows():
            details["smart"] = _get_smart_status_windows()
        elif is_linux():
            details["smart"] = _get_smart_status_linux()
        else:
            details["smart"] = "不支持的平台"
    except Exception as e:
        details["smart"] = f"SMART 检查异常: {e}"

    # --- 分区使用情况 ---
    partitions: List[Dict[str, Any]] = []
    disk_warn_threshold = get_config("thresholds.disk_percent_warn", 80)
    disk_crit_threshold = get_config("thresholds.disk_percent_crit", 90)
    free_gb_warn = get_config("thresholds.disk_free_gb_warn", 20)

    try:
        for part in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(part.mountpoint)
                part_info = {
                    "device": part.device,
                    "mountpoint": part.mountpoint,
                    "fstype": part.fstype,
                    "total_gb": round(usage.total / (1024 ** 3), 1),
                    "used_gb": round(usage.used / (1024 ** 3), 1),
                    "free_gb": round(usage.free / (1024 ** 3), 1),
                    "percent": round(usage.percent, 1),
                }
                # 标记预警
                if usage.percent >= disk_crit_threshold:
                    part_info["alert"] = "critical"
                elif usage.percent >= disk_warn_threshold or usage.free / (1024 ** 3) < free_gb_warn:
                    part_info["alert"] = "warning"
                else:
                    part_info["alert"] = "normal"
                partitions.append(part_info)
            except PermissionError:
                continue
            except Exception:
                continue
    except Exception:
        pass

    details["partitions"] = partitions

    # --- 判断状态 ---
    status = SEVERITY.GOOD
    messages = []

    if "预警" in details.get("smart", "") or "故障" in details.get("smart", "") or "失败" in details.get("smart", ""):
        status = SEVERITY.ERROR
        messages.append(details["smart"])

    crit_parts = [p for p in partitions if p.get("alert") == "critical"]
    warn_parts = [p for p in partitions if p.get("alert") == "warning"]

    if crit_parts:
        status = SEVERITY.ERROR
        names = ", ".join(p["mountpoint"] for p in crit_parts)
        messages.append(f"分区空间严重不足: {names}")
    elif warn_parts:
        status = SEVERITY.WARN
        names = ", ".join(p["mountpoint"] for p in warn_parts)
        messages.append(f"分区空间偏低: {names}")

    if not messages:
        messages.append("磁盘状态正常")

    return {
        "status": status,
        "message": "；".join(messages),
        "details": details,
    }
