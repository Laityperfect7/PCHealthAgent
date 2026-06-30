"""
事件日志诊断：系统错误、蓝屏、意外关机事件
"""

import re
import subprocess
from datetime import datetime, timedelta
from typing import Any, Dict, List

from pchealth.constants import is_windows, is_linux, SEVERITY, get_bugcheck_info
from pchealth.config import get_config


def _parse_bsod_events_windows(days: int) -> List[Dict[str, str]]:
    """通过 PowerShell 获取蓝屏事件 (Event ID 1001)"""
    try:
        cmd = (
            f'Get-WinEvent -FilterHashtable @{{LogName="System"; ID=1001}} '
            f'-MaxEvents 20 | Where-Object {{ $_.TimeCreated -gt (Get-Date).AddDays(-{days}) }} '
            f'| Select-Object -Property TimeCreated, Message | ConvertTo-Json'
        )
        result = subprocess.run(
            ["powershell", "-Command", cmd],
            capture_output=True, text=True, timeout=30
        )
        if not result.stdout.strip():
            return []
        import json
        raw = json.loads(result.stdout)
        if isinstance(raw, dict):
            raw = [raw]
        events = []
        for entry in raw:
            time_str = entry.get("TimeCreated", "")
            message = entry.get("Message", "")
            # 提取 BugCheck 代码
            code_match = re.search(r"(0x[0-9A-Fa-f]{8})", message)
            bugcheck_code = code_match.group(1) if code_match else "未知"
            events.append({
                "time": time_str,
                "bugcheck_code": bugcheck_code,
                "info": get_bugcheck_info(bugcheck_code),
            })
        return events
    except Exception:
        return []


def _parse_crash_events_windows(days: int) -> int:
    """通过 PowerShell 获取意外关机事件 (Event ID 6008) 数量"""
    try:
        cmd = (
            f'Get-WinEvent -FilterHashtable @{{LogName="System"; ID=6008}} '
            f'-MaxEvents 50 | Where-Object {{ $_.TimeCreated -gt (Get-Date).AddDays(-{days}) }} '
            f'| Measure-Object | Select-Object -ExpandProperty Count'
        )
        result = subprocess.run(
            ["powershell", "-Command", cmd],
            capture_output=True, text=True, timeout=30
        )
        count = result.stdout.strip()
        return int(count) if count.isdigit() else 0
    except Exception:
        return 0


def _parse_error_events_windows(days: int) -> int:
    """获取系统日志中的 Error/Critical 事件数量"""
    try:
        cmd = (
            f'Get-WinEvent -FilterHashtable @{{LogName="System"; Level=1,2}} '
            f'-MaxEvents 200 | Where-Object {{ $_.TimeCreated -gt (Get-Date).AddDays(-{days}) }} '
            f'| Measure-Object | Select-Object -ExpandProperty Count'
        )
        result = subprocess.run(
            ["powershell", "-Command", cmd],
            capture_output=True, text=True, timeout=60
        )
        count = result.stdout.strip()
        return int(count) if count.isdigit() else 0
    except Exception:
        return 0


def _parse_journal_errors_linux(days: int) -> int:
    """通过 journalctl 获取最近的 critical/error 日志数量"""
    try:
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        result = subprocess.run(
            ["journalctl", "-p", "3", "--since", since, "-q"],
            capture_output=True, text=True, timeout=30
        )
        lines = [l for l in result.stdout.splitlines() if l.strip()]
        return len(lines)
    except Exception:
        return 0


def check_event_log() -> Dict[str, Any]:
    """
    检查系统事件日志中的错误、蓝屏和意外关机记录。

    Returns:
        dict: {"status": ..., "message": ..., "details": {"error_count": ..., "bsod_count": ..., "crash_count": ..., "bsod_details": [...]}}
    """
    days = get_config("scan.event_log_days", 14)
    details: Dict[str, Any] = {
        "error_count": 0,
        "bsod_count": 0,
        "crash_count": 0,
        "bsod_details": [],
        "days_scanned": days,
    }

    if is_windows():
        details["error_count"] = _parse_error_events_windows(days)
        details["bsod_details"] = _parse_bsod_events_windows(days)
        details["bsod_count"] = len(details["bsod_details"])
        details["crash_count"] = _parse_crash_events_windows(days)
    elif is_linux():
        details["error_count"] = _parse_journal_errors_linux(days)
    else:
        details["error_count"] = None

    # --- 判断状态 ---
    crash_warn = get_config("thresholds.crash_count_warn", 3)
    error_warn = get_config("thresholds.error_event_count_warn", 10)

    status = SEVERITY.GOOD
    messages = []

    if details["bsod_count"] and details["bsod_count"] > 0:
        status = SEVERITY.ERROR
        codes = ", ".join(ev["bugcheck_code"] for ev in details["bsod_details"])
        messages.append(f"检测到 {details['bsod_count']} 次蓝屏 (BugCheck: {codes})")

    if details["crash_count"] and details["crash_count"] >= crash_warn:
        if status != SEVERITY.ERROR:
            status = SEVERITY.WARN
        messages.append(f"检测到 {details['crash_count']} 次意外关机")

    if details["error_count"] is not None and details["error_count"] >= error_warn:
        if status != SEVERITY.ERROR:
            status = SEVERITY.WARN
        messages.append(f"近 {days} 天有 {details['error_count']} 条系统错误/严重事件")

    if not messages:
        messages.append(f"近 {days} 天未检测到严重系统事件")

    return {
        "status": status,
        "message": "；".join(messages),
        "details": details,
    }
