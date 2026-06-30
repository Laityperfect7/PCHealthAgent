"""
系统文件修复：SFC / DISM (Windows) / fsck (Linux)
需要管理员/root 权限。
"""

import ctypes
import os
import subprocess
from typing import Any, Dict

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config


def _is_admin() -> bool:
    """检测当前进程是否具有管理员权限。"""
    try:
        if is_windows():
            return ctypes.windll.shell32.IsUserAnAdmin() != 0
        else:
            return os.geteuid() == 0
    except Exception:
        return False


def _run_sfc() -> Dict[str, Any]:
    """Windows: 运行 sfc /scannow 并返回结果。"""
    try:
        proc = subprocess.run(
            ["sfc", "/scannow"],
            capture_output=True, text=True, timeout=1800,
        )
        output = proc.stdout + proc.stderr
        success = proc.returncode == 0
        return {"success": success, "output": output, "action": "sfc"}
    except subprocess.TimeoutExpired:
        return {"success": False, "output": "SFC 扫描超时（超过30分钟）", "action": "sfc"}
    except FileNotFoundError:
        return {"success": False, "output": "未找到 sfc 命令", "action": "sfc"}
    except Exception as e:
        return {"success": False, "output": f"SFC 执行异常: {e}", "action": "sfc"}


def _run_dism() -> Dict[str, Any]:
    """Windows: 运行 DISM 修复命令。"""
    try:
        proc = subprocess.run(
            ["dism", "/online", "/cleanup-image", "/restorehealth"],
            capture_output=True, text=True, timeout=3600,
        )
        output = proc.stdout + proc.stderr
        success = proc.returncode == 0
        return {"success": success, "output": output, "action": "dism"}
    except subprocess.TimeoutExpired:
        return {"success": False, "output": "DISM 修复超时（超过60分钟）", "action": "dism"}
    except FileNotFoundError:
        return {"success": False, "output": "未找到 dism 命令", "action": "dism"}
    except Exception as e:
        return {"success": False, "output": f"DISM 执行异常: {e}", "action": "dism"}


def _run_fsck() -> Dict[str, Any]:
    """Linux: 运行 fsck 检查（仅检查，不自动修复）。"""
    try:
        proc = subprocess.run(
            ["fsck", "-N"],  # -N: 仅显示将要执行的操作，不实际修复
            capture_output=True, text=True, timeout=60,
        )
        output = proc.stdout + proc.stderr
        success = proc.returncode in (0, 1)  # fsck 返回 0(正常) 或 1(已修复错误)
        return {"success": success, "output": output, "action": "fsck"}
    except subprocess.TimeoutExpired:
        return {"success": False, "output": "fsck 检查超时", "action": "fsck"}
    except FileNotFoundError:
        return {"success": False, "output": "未找到 fsck 命令", "action": "fsck"}
    except Exception as e:
        return {"success": False, "output": f"fsck 执行异常: {e}", "action": "fsck"}


def main(action: str = "sfc") -> Dict[str, Any]:
    """
    系统文件修复入口。

    Args:
        action: 修复类型 — "sfc", "dism", "fsck", 或 "all"

    Returns:
        dict: {"success": bool, "output": str, "action": str, "admin_required": bool}
    """
    if not _is_admin():
        return {
            "success": False,
            "output": "系统文件修复需要管理员/root 权限，请以管理员身份重新运行。",
            "action": action,
            "admin_required": True,
        }

    results: Dict[str, Any] = {"success": True, "output": "", "action": action}

    if is_windows():
        if action in ("sfc", "all"):
            result = _run_sfc()
            results["output"] += f"[SFC] {'成功' if result['success'] else '失败'}\n{result['output']}\n\n"
            results["success"] = results["success"] and result["success"]
            results["action"] = "sfc"

        if action in ("dism", "all"):
            result = _run_dism()
            results["output"] += f"[DISM] {'成功' if result['success'] else '失败'}\n{result['output']}\n\n"
            results["success"] = results["success"] and result["success"]
            if results["action"] not in ("sfc", "all"):
                results["action"] = "dism"
            else:
                results["action"] = "sfc+dism"

    elif is_linux():
        if action in ("fsck", "all"):
            result = _run_fsck()
            results["output"] += f"[fsck] {'成功' if result['success'] else '失败'}\n{result['output']}\n\n"
            results["success"] = results["success"] and result["success"]
            results["action"] = "fsck"
    else:
        results["success"] = False
        results["output"] = "当前平台不支持系统文件修复。"
        results["action"] = "unsupported"

    if not results["output"]:
        results["output"] = "未执行任何操作。"

    return results
