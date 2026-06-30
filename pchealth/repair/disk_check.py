"""
磁盘检查与修复：chkdsk (Windows) / fsck + smartctl (Linux)
需要管理员/root 权限，部分操作需要重启。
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


def _check_admin() -> Dict[str, Any]:
    """检测管理员权限，返回结果。"""
    if not _is_admin():
        return {
            "success": False,
            "output": "磁盘检查需要管理员/root 权限，请以管理员身份重新运行。",
            "requires_reboot": False,
        }
    return {"success": True}


def _run_chkdsk(force_fix: bool = False) -> Dict[str, Any]:
    """Windows: 运行 chkdsk 检查。

    Args:
        force_fix: 如果为 True，使用 /f 参数修复；否则仅检查（只读模式）。
    """
    try:
        if force_fix:
            # /f 修复需要锁定卷，通常需要重启
            proc = subprocess.run(
                ["chkdsk", "C:", "/f"],
                capture_output=True, text=True, timeout=120,
                input="n\n",  # 默认不在本次启动时卸载卷
            )
            output = proc.stdout + proc.stderr
            requires_reboot = "计划" in output or "下次" in output or "restart" in output.lower()
            return {
                "success": proc.returncode == 0 or requires_reboot,
                "output": output,
                "requires_reboot": requires_reboot,
            }
        else:
            proc = subprocess.run(
                ["chkdsk", "C:"],
                capture_output=True, text=True, timeout=120,
            )
            return {
                "success": proc.returncode == 0,
                "output": proc.stdout + proc.stderr,
                "requires_reboot": False,
            }
    except subprocess.TimeoutExpired:
        return {"success": False, "output": "chkdsk 执行超时", "requires_reboot": False}
    except FileNotFoundError:
        return {"success": False, "output": "未找到 chkdsk 命令", "requires_reboot": False}
    except Exception as e:
        return {"success": False, "output": f"chkdsk 执行异常: {e}", "requires_reboot": False}


def _run_smartctl() -> Dict[str, Any]:
    """Linux: 使用 smartctl 进行磁盘健康检查。"""
    try:
        # 获取磁盘列表
        scan_result = subprocess.run(
            ["smartctl", "--scan"], capture_output=True, text=True, timeout=30
        )
        if scan_result.returncode != 0 or not scan_result.stdout.strip():
            return {"success": False, "output": "未检测到可用磁盘，或 smartctl 不可用。", "smart_data": None}

        disks = [line.split()[0] for line in scan_result.stdout.splitlines() if line.strip()]
        results = []
        for disk in disks[:3]:  # 最多检查3个磁盘
            try:
                proc = subprocess.run(
                    ["smartctl", "-a", disk],
                    capture_output=True, text=True, timeout=60,
                )
                health_ok = "PASSED" in proc.stdout
                results.append({"disk": disk, "healthy": health_ok, "output": proc.stdout[:2000]})
            except Exception as e:
                results.append({"disk": disk, "healthy": False, "output": str(e)})

        all_healthy = all(r["healthy"] for r in results)
        return {
            "success": all_healthy,
            "output": "\n".join(f"{r['disk']}: {'正常' if r['healthy'] else '异常'}" for r in results),
            "smart_data": results,
        }
    except FileNotFoundError:
        return {"success": False, "output": "未安装 smartctl，请执行: sudo apt install smartmontools 或 sudo yum install smartmontools", "smart_data": None}
    except Exception as e:
        return {"success": False, "output": f"SMART 检查异常: {e}", "smart_data": None}


def main(auto_confirm: bool = False) -> Dict[str, Any]:
    """
    磁盘检查入口。

    Args:
        auto_confirm: 是否自动确认需要交互的操作（默认 False）

    Returns:
        dict: {"success": bool, "output": str, "requires_reboot": bool, "suggestions": list}
    """
    # 权限检查
    admin_result = _check_admin()
    if not admin_result["success"]:
        return {**admin_result, "suggestions": ["请以管理员身份运行"]}

    result: Dict[str, Any] = {
        "success": True,
        "output": "",
        "requires_reboot": False,
        "suggestions": [],
    }

    if is_windows():
        # 先尝试只读检查
        chk_result = _run_chkdsk(force_fix=False)
        result["output"] += f"[chkdsk 只读检查]\n{chk_result['output']}\n\n"

        # 如果有问题，建议修复
        if "错误" in chk_result["output"] or "error" in chk_result["output"].lower():
            result["suggestions"].append("检测到磁盘错误，建议运行 chkdsk /f 进行修复（可能需要重启）")
            if auto_confirm:
                fix_result = _run_chkdsk(force_fix=True)
                result["output"] += f"[chkdsk /f 修复]\n{fix_result['output']}\n\n"
                if fix_result["requires_reboot"]:
                    result["requires_reboot"] = True
                    result["suggestions"].append("已安排磁盘修复，请重启计算机以完成修复。")
            else:
                result["suggestions"].append("请手动运行: chkdsk C: /f 并在提示时确认")

    elif is_linux():
        smart_result = _run_smartctl()
        result["output"] += f"[SMART 健康检查]\n{smart_result['output']}\n\n"
        result["success"] = result["success"] and smart_result["success"]

        if not smart_result["success"]:
            result["suggestions"].append("磁盘 SMART 报告异常，建议备份重要数据并检查磁盘健康状况。")

        # fsck 需要卸载分区，通常需要重启进入恢复模式
        result["suggestions"].append(
            "如需文件系统检查，请在恢复模式下运行: fsck -f /dev/sdXY（需要先卸载对应分区）"
        )
    else:
        result["success"] = False
        result["output"] = "当前平台不支持磁盘检查。"
        result["suggestions"].append("请使用系统自带的磁盘工具进行检查。")

    if not result["output"]:
        result["output"] = "未执行任何操作。"

    return result
