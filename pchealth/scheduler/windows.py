"""
Windows 定时任务：使用 schtasks.exe 创建/移除计划任务。
仅在 Windows 上可用。
"""

import subprocess
import sys
from typing import Dict, Any

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config


TASK_QUICK = "PCHealthAgent_QuickScan"
TASK_FULL = "PCHealthAgent_FullScan"
EXECUTABLE = sys.executable


def _run_schtask(*args: str) -> Dict[str, Any]:
    """执行 schtasks 命令并返回结果。"""
    try:
        proc = subprocess.run(
            ["schtasks"] + list(args),
            capture_output=True, text=True, timeout=30,
        )
        success = proc.returncode == 0
        output = proc.stdout + proc.stderr
        return {"success": success, "output": output}
    except FileNotFoundError:
        return {"success": False, "output": "未找到 schtasks 命令"}
    except subprocess.TimeoutExpired:
        return {"success": False, "output": "schtasks 命令超时"}
    except Exception as e:
        return {"success": False, "output": f"执行异常: {e}"}


def install_schedule(quick_scan_hours: int = 4, full_scan_hour: int = 3) -> Dict[str, Any]:
    """
    安装 Windows 计划任务。

    Args:
        quick_scan_hours: 快速扫描间隔（小时）
        full_scan_hour: 全量扫描执行时间（小时，24小时制，默认凌晨3点）

    Returns:
        dict: {"success": bool, "output": str, "tasks": list}
    """
    if not is_windows():
        return {"success": False, "output": "此功能仅支持 Windows 系统。", "tasks": []}

    results = []

    # 快速扫描任务
    quick_result = _run_schtask(
        "/Create", "/TN", TASK_QUICK,
        "/TR", f'"{EXECUTABLE}" -m pchealth scan --quick',
        "/SC", "HOURLY",
        "/MO", str(quick_scan_hours),
        "/F",
    )
    results.append({"task": TASK_QUICK, "success": quick_result["success"], "output": quick_result["output"]})

    # 全量扫描任务
    full_result = _run_schtask(
        "/Create", "/TN", TASK_FULL,
        "/TR", f'"{EXECUTABLE}" -m pchealth scan',
        "/SC", "DAILY",
        "/ST", f"{full_scan_hour:02d}:00",
        "/F",
    )
    results.append({"task": TASK_FULL, "success": full_result["success"], "output": full_result["output"]})

    all_success = all(r["success"] for r in results)
    return {
        "success": all_success,
        "output": "计划任务安装完成" if all_success else "部分任务安装失败",
        "tasks": results,
    }


def uninstall_schedule() -> Dict[str, Any]:
    """
    卸载 Windows 计划任务。

    Returns:
        dict: {"success": bool, "output": str, "tasks": list}
    """
    if not is_windows():
        return {"success": False, "output": "此功能仅支持 Windows 系统。", "tasks": []}

    results = []
    for task_name in [TASK_QUICK, TASK_FULL]:
        result = _run_schtask("/Delete", "/TN", task_name, "/F")
        results.append({"task": task_name, "success": result["success"], "output": result["output"]})

    all_success = all(r["success"] for r in results)
    return {
        "success": all_success,
        "output": "计划任务已移除" if all_success else "部分任务移除失败",
        "tasks": results,
    }
