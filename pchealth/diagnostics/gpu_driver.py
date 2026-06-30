"""
GPU 驱动诊断：显卡信息、驱动版本、过期检测
"""

import re
import subprocess
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config


VIRTUAL_GPU_KEYWORDS = ["virtual", "mirror", "indirect", "远程", "虚拟", "rdp", "displayonly"]


def _is_virtual_gpu(name: str) -> bool:
    """检测是否为虚拟/远程显示适配器"""
    name_lower = name.lower()
    return any(kw in name_lower for kw in VIRTUAL_GPU_KEYWORDS)


def _get_gpu_info_windows() -> List[Dict[str, Any]]:
    """通过 PowerShell 获取 Windows 显卡信息"""
    gpus: List[Dict[str, Any]] = []
    try:
        cmd = (
            'Get-CimInstance Win32_VideoController | '
            'Select-Object Name, DriverVersion, DriverDate, AdapterRAM | '
            'Sort-Object AdapterRAM -Descending | ConvertTo-Json'
        )
        result = subprocess.run(
            ["powershell", "-Command", cmd],
            capture_output=True, text=True, timeout=30
        )
        if result.stdout.strip():
            import json
            raw = json.loads(result.stdout)
            if isinstance(raw, dict):
                raw = [raw]
            for entry in raw:
                name = entry.get("Name", "未知显卡")
                ram_bytes = entry.get("AdapterRAM", 0) or 0
                gpus.append({
                    "name": name,
                    "driver_version": entry.get("DriverVersion", "未知"),
                    "driver_date": entry.get("DriverDate", "未知"),
                    "adapter_ram_gb": round(ram_bytes / (1024 ** 3), 1) if ram_bytes else 0,
                    "is_virtual": _is_virtual_gpu(name),
                })
    except Exception:
        pass
    return gpus


def _get_gpu_info_linux() -> List[Dict[str, Any]]:
    """通过 lspci 获取 Linux GPU 信息"""
    gpus: List[Dict[str, Any]] = []
    try:
        result = subprocess.run(
            ["lspci", "-v"], capture_output=True, text=True, timeout=15
        )
        # 查找 VGA/3D 控制器
        blocks = re.split(r"\n(?=\d{2}:\d{2}\.\d)", result.stdout)
        for block in blocks:
            if "VGA" in block or "3D" in block:
                name_match = re.search(r"(VGA|3D).*?: (.+)", block)
                name = name_match.group(2).strip() if name_match else "未知显卡"
                driver_match = re.search(r"Kernel driver in use: (\S+)", block)
                driver = driver_match.group(1) if driver_match else "未知"
                gpus.append({
                    "name": name,
                    "driver_version": driver,
                    "driver_date": "未知",
                    "adapter_ram_gb": 0,
                    "is_virtual": _is_virtual_gpu(name),
                })
    except Exception:
        pass
    return gpus


def _check_driver_age(driver_date_str: str, threshold_days: int) -> Optional[Dict[str, Any]]:
    """检查驱动发布日期是否过期"""
    if driver_date_str in ("未知", None, ""):
        return None
    try:
        # 尝试多种日期格式
        for fmt in ["%Y%m%d%H%M%S.%f%z", "%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y"]:
            try:
                driver_date = datetime.strptime(driver_date_str.split("+")[0].split("-")[0][:10], fmt[:10])
                break
            except (ValueError, IndexError):
                continue
        else:
            # 使用 ISO 格式的简单截取
            if len(driver_date_str) >= 8:
                try:
                    driver_date = datetime.strptime(driver_date_str[:8], "%Y%m%d")
                except ValueError:
                    return None
            else:
                return None
        age_days = (datetime.now() - driver_date).days
        return {"date": driver_date_str, "age_days": age_days, "outdated": age_days > threshold_days}
    except Exception:
        return None


def check_gpu_driver() -> Dict[str, Any]:
    """
    检查 GPU 及驱动状态（显卡型号、驱动版本、是否过期）。

    Returns:
        dict: {"status": ..., "message": ..., "details": {"gpus": [...], "virtual_gpu_count": ...}}
    """
    threshold_days = get_config("thresholds.driver_age_days_warn", 365)

    gpus: List[Dict[str, Any]] = []
    try:
        if is_windows():
            gpus = _get_gpu_info_windows()
        elif is_linux():
            gpus = _get_gpu_info_linux()
    except Exception:
        pass

    # 分析每张显卡的驱动年龄
    virtual_count = 0
    outdated_gpus = []
    for gpu in gpus:
        if gpu.get("is_virtual"):
            virtual_count += 1
        age_info = _check_driver_age(gpu.get("driver_date", ""), threshold_days)
        gpu["driver_age_info"] = age_info
        if age_info and age_info.get("outdated"):
            outdated_gpus.append(gpu)

    physical_count = len(gpus) - virtual_count

    # --- 判断状态 ---
    status = SEVERITY.GOOD
    messages = []

    if not gpus:
        status = SEVERITY.INFO
        messages.append("未检测到 GPU 信息")
    elif outdated_gpus:
        status = SEVERITY.WARN
        names = ", ".join(g["name"] for g in outdated_gpus)
        messages.append(f"驱动过期 (超过 {threshold_days} 天): {names}")
    else:
        messages.append(f"检测到 {physical_count} 个物理 GPU，驱动均在有效期内")

    if virtual_count > 0:
        messages.append(f"注意: 检测到 {virtual_count} 个虚拟显示适配器")

    return {
        "status": status,
        "message": "；".join(messages),
        "details": {
            "gpus": gpus,
            "virtual_gpu_count": virtual_count,
            "physical_gpu_count": physical_count,
        },
    }
