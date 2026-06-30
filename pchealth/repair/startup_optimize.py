"""
启动项优化：列出启动项、标记建议禁用的项目、提供禁用/启用接口。
"""

import os
import subprocess
from typing import Any, Dict, List

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config

# 系统关键进程列表（不应被禁用）
SYSTEM_CRITICAL_PROCESSES = {
    "SecurityHealthSystray.exe", "SecurityHealthService.exe",
    "msseces.exe", "MsMpEng.exe",  # Windows Defender
    "sihost.exe", "taskhostw.exe", "RuntimeBroker.exe",
    "explorer.exe", "fontdrvhost.exe",
    "audiodg.exe", "conhost.exe",
    "systemd", "dbus-daemon", "polkitd", "accounts-daemon",
    "upowerd", "NetworkManager", "wpa_supplicant",
}


def _get_windows_startup_items() -> List[Dict[str, Any]]:
    """获取 Windows 启动项（通过 PowerShell）。"""
    try:
        cmd = (
            "Get-CimInstance Win32_StartupCommand | "
            "Select-Object Name, Command, Location, User | "
            "ConvertTo-Json"
        )
        result = subprocess.run(
            ["powershell", "-Command", cmd],
            capture_output=True, text=True, timeout=30,
        )
        if not result.stdout.strip():
            return []
        import json
        raw = json.loads(result.stdout)
        if isinstance(raw, dict):
            raw = [raw]
        items = []
        for entry in raw:
            name = entry.get("Name", "未知")
            command = entry.get("Command", "")
            location = entry.get("Location", "")
            items.append({
                "name": name,
                "command": command,
                "location": location,
                "platform": "windows",
            })
        return items
    except Exception:
        return []


def _get_linux_startup_items() -> List[Dict[str, Any]]:
    """获取 Linux 自启动项（systemd user services + autostart .desktop）。"""
    items: List[Dict[str, Any]] = []
    home = os.path.expanduser("~")

    # 检查 autostart 目录
    autostart_dirs = [
        os.path.join(home, ".config", "autostart"),
        "/etc/xdg/autostart",
    ]
    for ad in autostart_dirs:
        try:
            if os.path.isdir(ad):
                for fname in os.listdir(ad):
                    if fname.endswith(".desktop"):
                        fpath = os.path.join(ad, fname)
                        with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                            content = f.read()
                        name = fname.replace(".desktop", "")
                        for line in content.splitlines():
                            if line.startswith("Name="):
                                name = line.split("=", 1)[1]
                                break
                        items.append({
                            "name": name,
                            "command": fpath,
                            "location": ad,
                            "platform": "linux",
                        })
        except Exception:
            pass

    # 检查 systemd 用户服务
    try:
        proc = subprocess.run(
            ["systemctl", "--user", "list-unit-files", "--type=service", "--state=enabled"],
            capture_output=True, text=True, timeout=15,
        )
        for line in proc.stdout.splitlines():
            if line.strip() and not line.startswith("UNIT") and not line.startswith(" "):
                parts = line.split()
                if parts:
                    svc_name = parts[0]
                    items.append({
                        "name": svc_name,
                        "command": f"systemd user service: {svc_name}",
                        "location": "systemd-user",
                        "platform": "linux",
                    })
    except Exception:
        pass

    return items


def _should_disable(item: Dict[str, Any]) -> bool:
    """
    判断启动项是否「建议禁用」。
    规则：
    - 包含已知系统关键进程名 -> 不禁用
    - 包含已知安全软件特征 -> 不禁用
    - 位置在系统目录 (System32/Windows) -> 不禁用 (但标记为系统项)
    - 其他 -> 建议禁用
    """
    name = item.get("name", "")
    command = item.get("command", "")
    location = item.get("location", "")

    # 1. 匹配系统关键进程名
    for crit in SYSTEM_CRITICAL_PROCESSES:
        if crit.lower() in name.lower() or crit.lower() in command.lower():
            return False

    # 2. 安全软件白名单
    security_keywords = ["defender", "antivirus", "antimalware", "firewall",
                         "security", "safe", "protect", "avast", "avg", "kaspersky",
                         "mcafee", "norton", "bitdefender", "eset", "malwarebytes"]
    name_cmd = (name + command).lower()
    for kw in security_keywords:
        if kw in name_cmd:
            return False

    # 3. 系统目录下的项（标记但不禁用）
    system_dirs = ["system32", "windows\\", "program files\\windows",
                   "/usr/lib/systemd", "/usr/share", "/etc/xdg"]
    loc_lower = location.lower()
    for sd in system_dirs:
        if sd in loc_lower:
            return False

    # 4. 驱动类
    if ".sys" in command.lower() or "driver" in name.lower() or ".ko" in command.lower():
        return False

    # 默认：可禁用的启动项
    return True


def list_startup_items() -> List[Dict[str, Any]]:
    """获取所有启动项并标记建议禁用的项目。"""
    if is_windows():
        items = _get_windows_startup_items()
    elif is_linux():
        items = _get_linux_startup_items()
    else:
        items = []

    for item in items:
        item["suggest_disable"] = _should_disable(item)

    return items


def disable_item(name_or_index: str) -> Dict[str, Any]:
    """禁用指定的启动项。

    Args:
        name_or_index: 启动项名称或索引。

    Returns:
        dict: {"success": bool, "message": str}
    """
    items = list_startup_items()
    target = None
    if name_or_index.isdigit():
        idx = int(name_or_index)
        if 0 <= idx < len(items):
            target = items[idx]
    else:
        target = next((i for i in items if i["name"] == name_or_index), None)

    if not target:
        return {"success": False, "message": f"未找到启动项: {name_or_index}"}

    if is_windows():
        try:
            subprocess.run(
                ["powershell", "-Command",
                 f"Get-CimInstance Win32_StartupCommand | Where-Object {{$_.Name -eq '{target['name']}'}} | "
                 "Remove-CimInstance"],
                capture_output=True, text=True, timeout=30,
            )
            return {"success": True, "message": f"已尝试禁用启动项: {target['name']}"}
        except Exception as e:
            return {"success": False, "message": f"禁用失败: {e}"}

    elif is_linux():
        if "systemd" in target.get("location", ""):
            svc_name = target["name"]
            try:
                subprocess.run(
                    ["systemctl", "--user", "disable", svc_name],
                    capture_output=True, text=True, timeout=15,
                )
                return {"success": True, "message": f"已禁用 systemd 服务: {svc_name}"}
            except Exception as e:
                return {"success": False, "message": f"禁用失败: {e}"}
        else:
            # .desktop 文件 — 移动到备份目录
            desktop_path = target["command"]
            backup_dir = os.path.join(os.path.expanduser("~"), ".config", "autostart_disabled")
            os.makedirs(backup_dir, exist_ok=True)
            try:
                fname = os.path.basename(desktop_path)
                os.rename(desktop_path, os.path.join(backup_dir, fname))
                return {"success": True, "message": f"已禁用启动项: {target['name']}（移动到 {backup_dir}）"}
            except Exception as e:
                return {"success": False, "message": f"禁用失败: {e}"}

    return {"success": False, "message": "当前平台不支持此操作。"}


def main() -> Dict[str, Any]:
    """
    启动项优化入口：列出所有启动项并返回建议。

    Returns:
        dict: {"total": int, "suggest_disable_count": int, "items": list}
    """
    items = list_startup_items()
    suggest_count = sum(1 for item in items if item.get("suggest_disable"))

    return {
        "total": len(items),
        "suggest_disable_count": suggest_count,
        "items": items,
    }
