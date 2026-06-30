"""
温度诊断：获取 CPU/GPU 温度
"""

import subprocess
from typing import Any, Dict, Optional, Tuple

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config


def _get_temp_windows() -> Tuple[Optional[float], Optional[float], str]:
    """Windows 下尝试多种方式获取温度"""
    # 方式1: wmi (Win32_PerfFormattedData_Counters_ThermalZoneInformation)
    try:
        result = subprocess.run(
            ["wmic", "/namespace:\\\\root\\wmi", "PATH", "MSAcpi_ThermalZoneTemperature",
             "get", "CurrentTemperature", "/format:list"],
            capture_output=True, text=True, timeout=15
        )
        for line in result.stdout.splitlines():
            if "CurrentTemperature" in line and "=" in line:
                val = line.split("=")[-1].strip()
                if val:
                    temp_c = float(val) / 10.0 - 273.15
                    if 10 < temp_c < 120:
                        return round(temp_c, 1), None, "wmi-acpi"
    except Exception:
        pass

    # 方式2: OpenHardwareMonitor / LibreHardwareMonitor (WMI 命名空间)
    try:
        result = subprocess.run(
            ["wmic", "/namespace:\\\\root\\OpenHardwareMonitor", "PATH", "Sensor",
             "get", "Name,SensorType,Value", "/format:csv"],
            capture_output=True, text=True, timeout=15
        )
        cpu_temp = None
        gpu_temp = None
        for line in result.stdout.splitlines():
            parts = line.split(",")
            if len(parts) < 4:
                continue
            name = parts[1].strip().lower()
            stype = parts[2].strip()
            try:
                value = float(parts[3].strip())
            except ValueError:
                continue
            if stype == "Temperature":
                if "cpu" in name and "core" in name:
                    if cpu_temp is None or value > cpu_temp:
                        cpu_temp = value
                elif "gpu" in name:
                    if gpu_temp is None or value > gpu_temp:
                        gpu_temp = value
        if cpu_temp is not None or gpu_temp is not None:
            return (
                round(cpu_temp, 1) if cpu_temp else None,
                round(gpu_temp, 1) if gpu_temp else None,
                "ohm"
            )
    except Exception:
        pass

    # 方式3: LibreHardwareMonitor (独立命名空间)
    try:
        result = subprocess.run(
            ["wmic", "/namespace:\\\\root\\LibreHardwareMonitor", "PATH", "Sensor",
             "get", "Name,SensorType,Value", "/format:csv"],
            capture_output=True, text=True, timeout=15
        )
        cpu_temp = None
        gpu_temp = None
        for line in result.stdout.splitlines():
            parts = line.split(",")
            if len(parts) < 4:
                continue
            name = parts[1].strip().lower()
            stype = parts[2].strip()
            try:
                value = float(parts[3].strip())
            except ValueError:
                continue
            if stype == "Temperature":
                if "cpu" in name and "core" in name:
                    if cpu_temp is None or value > cpu_temp:
                        cpu_temp = value
                elif "gpu" in name:
                    if gpu_temp is None or value > gpu_temp:
                        gpu_temp = value
        if cpu_temp is not None or gpu_temp is not None:
            return (
                round(cpu_temp, 1) if cpu_temp else None,
                round(gpu_temp, 1) if gpu_temp else None,
                "libre-hw-monitor"
            )
    except Exception:
        pass

    return None, None, "无法获取温度"


def _get_temp_linux() -> Tuple[Optional[float], Optional[float], str]:
    """Linux 下通过 /sys/class/thermal 获取温度"""
    import glob
    temps = []
    for zone in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        try:
            with open(zone, "r") as f:
                temp_mc = int(f.read().strip())
            temps.append(temp_mc / 1000.0)
            # 尝试读取类型
            type_file = zone.replace("/temp", "/type")
            try:
                with open(type_file, "r") as f:
                    ztype = f.read().strip()
            except Exception:
                ztype = "unknown"
        except Exception:
            continue
    if temps:
        return round(max(temps), 1), None, "/sys/class/thermal"
    return None, None, "无法获取温度"


def check_temperature() -> Dict[str, Any]:
    """
    获取 CPU 和 GPU 温度。

    Returns:
        dict: {"status": ..., "message": ..., "details": {"cpu_temp_c": ..., "gpu_temp_c": ..., "source": ...}}
    """
    cpu_temp: Optional[float] = None
    gpu_temp: Optional[float] = None
    source = "不支持的平台"

    try:
        if is_windows():
            cpu_temp, gpu_temp, source = _get_temp_windows()
        elif is_linux():
            cpu_temp, gpu_temp, source = _get_temp_linux()
    except Exception as e:
        source = f"温度获取异常: {e}"

    # --- 判断状态 ---
    cpu_warn = get_config("thresholds.cpu_temp_c_warn", 75)
    cpu_crit = get_config("thresholds.cpu_temp_c_crit", 90)

    status = SEVERITY.GOOD
    messages = []

    if cpu_temp is not None:
        if cpu_temp >= cpu_crit:
            status = SEVERITY.ERROR
            messages.append(f"CPU 温度过高 ({cpu_temp}°C)")
        elif cpu_temp >= cpu_warn:
            status = SEVERITY.WARN
            messages.append(f"CPU 温度偏高 ({cpu_temp}°C)")
        else:
            messages.append(f"CPU 温度正常 ({cpu_temp}°C)")
    else:
        messages.append("CPU 温度: 无法获取")
        status = SEVERITY.INFO

    if gpu_temp is not None:
        messages.append(f"GPU 温度: {gpu_temp}°C")
    elif source != "无法获取温度":
        messages.append("GPU 温度: 无法获取")

    return {
        "status": status,
        "message": "；".join(messages),
        "details": {
            "cpu_temp_c": cpu_temp,
            "gpu_temp_c": gpu_temp,
            "source": source,
        },
    }
