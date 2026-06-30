"""
常量定义: BugCheck 错误码表、垃圾类别、阈值、平台检测
"""

import platform
import sys

# =============================================
# 平台检测
# =============================================
WINDOWS = sys.platform == "win32"
LINUX = sys.platform.startswith("linux")


def is_windows() -> bool:
    return WINDOWS


def is_linux() -> bool:
    return LINUX


def get_platform_name() -> str:
    """返回人类可读的平台名称"""
    if WINDOWS:
        ver = sys.getwindowsversion()
        if ver.major == 10 and ver.build >= 22000:
            return f"Windows 11 (build {ver.build})"
        elif ver.major == 10:
            return f"Windows 10 (build {ver.build})"
        else:
            return f"Windows {ver.major} (build {ver.build})"
    elif LINUX:
        try:
            import distro
            return f"{distro.name(pretty=True)}"
        except ImportError:
            return f"Linux ({platform.release()})"
    else:
        return f"{platform.system()} {platform.release()}"


# =============================================
# 严重级别
# =============================================
class SEVERITY:
    GOOD = "good"
    INFO = "info"
    WARN = "warn"
    ERROR = "error"


# =============================================
# BugCheck 蓝屏错误码对照表 (Windows)
# =============================================
BUGCHECK_TABLE = {
    "0x0000009F": {
        "name": "DRIVER_POWER_STATE_FAILURE",
        "desc": "驱动程序未能处理电源状态转换（睡眠/唤醒/关机）",
        "fix": "更新显卡、网卡、芯片组驱动；禁用快速启动；检查虚拟设备驱动",
    },
    "0x0000007E": {
        "name": "SYSTEM_THREAD_EXCEPTION_NOT_HANDLED",
        "desc": "系统线程遇到未处理的异常",
        "fix": "更新显卡驱动；检查内存稳定性；卸载最近安装的软件",
    },
    "0x000000D1": {
        "name": "DRIVER_IRQL_NOT_LESS_OR_EQUAL",
        "desc": "驱动程序访问了无效内存地址",
        "fix": "更新网卡/显卡驱动；运行内存诊断；检查第三方杀毒软件",
    },
    "0x00000116": {
        "name": "VIDEO_TDR_ERROR",
        "desc": "显卡驱动超时未响应（TDR）",
        "fix": "更新/回滚显卡驱动；检查显卡散热；降低显卡频率；更换电源",
    },
    "0x00000133": {
        "name": "DPC_WATCHDOG_VIOLATION",
        "desc": "延迟过程调用超时，通常与存储或驱动有关",
        "fix": "更新SSD固件；更新存储控制器驱动；检查AHCI/RAID设置",
    },
    "0x0000003B": {
        "name": "SYSTEM_SERVICE_EXCEPTION",
        "desc": "系统服务执行时发生异常",
        "fix": "更新显卡驱动；检查内存；扫描病毒；检查系统文件完整性(sfc)",
    },
    "0x00000050": {
        "name": "PAGE_FAULT_IN_NONPAGED_AREA",
        "desc": "引用了无效的系统内存",
        "fix": "运行内存诊断(mdsched)；更新驱动；检查硬盘错误",
    },
    "0x0000001A": {
        "name": "MEMORY_MANAGEMENT",
        "desc": "严重的内存管理错误",
        "fix": "运行内存诊断；检查新安装的硬件；更新BIOS和驱动",
    },
    "0x00000024": {
        "name": "NTFS_FILE_SYSTEM",
        "desc": "NTFS文件系统错误",
        "fix": "运行 chkdsk /f；检查硬盘S.M.A.R.T.状态；更换SATA线缆",
    },
    "0x000000F4": {
        "name": "CRITICAL_OBJECT_TERMINATION",
        "desc": "关键系统进程意外终止",
        "fix": "检查硬盘连接/健康；更新存储驱动；检查内存稳定性",
    },
    "0x00000124": {
        "name": "WHEA_UNCORRECTABLE_ERROR",
        "desc": "硬件错误：CPU/内存/主板不稳定",
        "fix": "检查散热和温度；清除超频设置；更新BIOS；检查电源供电",
    },
    "0x0000000A": {
        "name": "IRQL_NOT_LESS_OR_EQUAL",
        "desc": "内核模式进程访问了无效内存",
        "fix": "更新驱动；运行内存诊断；检查硬件冲突",
    },
    "0x0000001E": {
        "name": "KMODE_EXCEPTION_NOT_HANDLED",
        "desc": "内核模式程序产生未处理的异常",
        "fix": "更新驱动；卸载最近安装的软件/硬件；检查内存",
    },
    "0x000000C4": {
        "name": "DRIVER_VERIFIER_DETECTED_VIOLATION",
        "desc": "驱动程序验证器检测到违规",
        "fix": "禁用驱动验证器(verifier /reset)；更新对应驱动",
    },
    "0x00000139": {
        "name": "KERNEL_SECURITY_CHECK_FAILURE",
        "desc": "内核检测到安全违规（内存损坏）",
        "fix": "运行内存诊断；更新驱动；扫描恶意软件",
    },
    "0x000000C5": {
        "name": "DRIVER_CORRUPTED_EXPOOL",
        "desc": "驱动程序损坏了系统内存池",
        "fix": "更新所有驱动；运行内存诊断；检查第三方软件",
    },
    "0x0000007A": {
        "name": "KERNEL_DATA_INPAGE_ERROR",
        "desc": "无法从磁盘读取内核数据到内存",
        "fix": "检查硬盘S.M.A.R.T.；更换SATA线缆；运行chkdsk",
    },
    "0x00000101": {
        "name": "CLOCK_WATCHDOG_TIMEOUT",
        "desc": "处理器时钟中断超时",
        "fix": "清除超频；更新BIOS；检查CPU散热和电压",
    },
    "0x00000119": {
        "name": "VIDEO_SCHEDULER_INTERNAL_ERROR",
        "desc": "显卡调度器内部错误",
        "fix": "更新/回滚显卡驱动；检查显卡硬件",
    },
    "0x000000EF": {
        "name": "CRITICAL_PROCESS_DIED",
        "desc": "关键系统进程已停止",
        "fix": "更新驱动；扫描病毒；检查系统文件(sfc /scannow)",
    },
    "0x00000154": {
        "name": "UNEXPECTED_STORE_EXCEPTION",
        "desc": "存储组件发生意外异常",
        "fix": "更新SSD固件；检查硬盘S.M.A.R.T.；更新存储驱动",
    },
    "0x0000003D": {
        "name": "INTERRUPT_EXCEPTION_NOT_HANDLED",
        "desc": "中断异常未处理",
        "fix": "检查新安装的硬件；更新驱动；检查BIOS设置",
    },
}


def get_bugcheck_info(code: str) -> dict:
    """根据 BugCheck 代码返回解读信息"""
    code = code.upper()
    if not code.startswith("0x"):
        code = "0x" + code
    # 补零到 8 位十六进制
    if len(code) > 2:
        hex_part = code[2:]
        code = "0x" + hex_part.zfill(8)

    if code in BUGCHECK_TABLE:
        return BUGCHECK_TABLE[code]
    return {
        "name": "未知错误码",
        "desc": f"错误码 {code} 不在已知列表中，请通过搜索引擎查询",
        "fix": "检查系统更新和驱动更新",
    }


# =============================================
# 垃圾文件类别
# =============================================
JUNK_CATEGORIES = {
    "temp": {
        "name": "临时文件",
        "icon": "📁",
        "description": "系统和应用程序临时文件",
        "risk": "low",
    },
    "cache": {
        "name": "缓存文件",
        "icon": "💾",
        "description": "浏览器缓存、包管理器缓存 (npm/pip/apt 等)",
        "risk": "low",
    },
    "logs": {
        "name": "日志文件",
        "icon": "📝",
        "description": "过大的 .log / .etl 日志文件",
        "risk": "low",
    },
    "downloads": {
        "name": "下载目录垃圾",
        "icon": "⬇️",
        "description": "Downloads 目录中的安装包、大文件",
        "risk": "medium",
    },
    "recycle": {
        "name": "回收站",
        "icon": "🗑️",
        "description": "回收站/Trash 中的文件",
        "risk": "low",
    },
    "updates": {
        "name": "旧更新缓存",
        "icon": "🔧",
        "description": "Windows Update / apt 旧补丁缓存",
        "risk": "low",
    },
    "shortcuts": {
        "name": "失效快捷方式",
        "icon": "🔗",
        "description": "指向不存在目标的快捷方式/符号链接",
        "risk": "low",
    },
}
