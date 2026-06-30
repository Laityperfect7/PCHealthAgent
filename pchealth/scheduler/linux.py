"""
Linux 定时任务：使用 crontab 创建/移除计划任务。
仅在 Linux 上可用。
"""

import subprocess
import sys
from typing import Dict, Any, List

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config


CRON_MARKER = "# PCHealthAgent_schedule"
EXECUTABLE = sys.executable


def _get_current_crontab() -> List[str]:
    """获取当前用户的 crontab 内容。"""
    try:
        proc = subprocess.run(
            ["crontab", "-l"],
            capture_output=True, text=True, timeout=10,
        )
        if proc.returncode == 0:
            return proc.stdout.splitlines()
        return []
    except Exception:
        return []


def _set_crontab(lines: List[str]) -> bool:
    """设置 crontab 内容。"""
    try:
        content = "\n".join(lines) + "\n" if lines else ""
        proc = subprocess.run(
            ["crontab", "-"],
            input=content, capture_output=True, text=True, timeout=15,
        )
        return proc.returncode == 0
    except Exception:
        return False


def install_schedule(quick_scan_hours: int = 4, full_scan_hour: int = 3) -> Dict[str, Any]:
    """
    安装 Linux crontab 定时任务。

    Args:
        quick_scan_hours: 快速扫描间隔（小时）
        full_scan_hour: 全量扫描执行时间（小时，24小时制，默认凌晨3点）

    Returns:
        dict: {"success": bool, "output": str, "entries": list}
    """
    if not is_linux():
        return {"success": False, "output": "此功能仅支持 Linux 系统。"}

    try:
        existing = _get_current_crontab()
        cleaned = [l for l in existing if CRON_MARKER not in l]

        new_entries = [
            f"0 */{quick_scan_hours} * * * {EXECUTABLE} -m pchealth scan --quick {CRON_MARKER}",
            f"0 {full_scan_hour} * * * {EXECUTABLE} -m pchealth scan {CRON_MARKER}",
        ]
        cleaned.extend(new_entries)

        success = _set_crontab(cleaned)
        return {
            "success": success,
            "output": "crontab 定时任务安装成功" if success else "crontab 写入失败",
            "entries": new_entries,
        }
    except Exception as e:
        return {"success": False, "output": f"安装定时任务异常: {e}"}


def uninstall_schedule() -> Dict[str, Any]:
    """
    移除 crontab 中的 PCHealthAgent 定时任务。

    Returns:
        dict: {"success": bool, "output": str}
    """
    if not is_linux():
        return {"success": False, "output": "此功能仅支持 Linux 系统。"}

    try:
        existing = _get_current_crontab()
        cleaned = [l for l in existing if CRON_MARKER not in l]

        removed_count = len(existing) - len(cleaned)
        success = _set_crontab(cleaned)

        if removed_count == 0:
            return {"success": True, "output": "未找到 PCHealthAgent 定时任务，无需移除。"}

        return {
            "success": success,
            "output": f"已移除 {removed_count} 条定时任务" if success else "crontab 写入失败",
        }
    except Exception as e:
        return {"success": False, "output": f"移除定时任务异常: {e}"}
