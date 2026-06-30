"""
实时监控面板：CPU、内存、磁盘IO、网络速度、温度。
使用 rich 库实现动态刷新显示，支持 Ctrl+C 优雅退出。
"""

import signal
import sys
import time
from datetime import datetime
from typing import Any, Dict, Optional

import psutil

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config

try:
    from rich.console import Console
    from rich.table import Table
    from rich.live import Live
    from rich.panel import Panel
    from rich.text import Text
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

# 上次网络IO计数（用于计算速率）
_prev_net_io: Optional[Dict[str, int]] = None
_prev_disk_io: Optional[Dict[str, int]] = None
_prev_time: Optional[float] = None


def _get_cpu_temp() -> Optional[float]:
    """获取 CPU 温度（跨平台尝试）。"""
    try:
        temps = psutil.sensors_temperatures()
        for name, entries in temps.items():
            for entry in entries:
                if entry.current and entry.current > 0:
                    return entry.current
        return None
    except Exception:
        return None


def _get_network_speed() -> Dict[str, float]:
    """计算网络每秒收发速率 (KB/s)。"""
    global _prev_net_io, _prev_time
    try:
        net = psutil.net_io_counters()
        now = time.time()
        result = {"sent_kbps": 0.0, "recv_kbps": 0.0}
        if _prev_net_io is not None and _prev_time is not None:
            elapsed = now - _prev_time
            if elapsed > 0:
                result["sent_kbps"] = round((net.bytes_sent - _prev_net_io["sent"]) / elapsed / 1024, 1)
                result["recv_kbps"] = round((net.bytes_recv - _prev_net_io["recv"]) / elapsed / 1024, 1)
        _prev_net_io = {"sent": net.bytes_sent, "recv": net.bytes_recv}
        _prev_time = now
        return result
    except Exception:
        return {"sent_kbps": 0.0, "recv_kbps": 0.0}


def _get_disk_io_speed() -> Dict[str, float]:
    """计算磁盘每秒读写速率 (MB/s)。"""
    global _prev_disk_io
    try:
        io = psutil.disk_io_counters()
        now = time.time()
        result = {"read_mbps": 0.0, "write_mbps": 0.0}
        if _prev_disk_io is not None and _prev_time is not None:
            elapsed = now - _prev_time
            if elapsed > 0:
                result["read_mbps"] = round((io.read_bytes - _prev_disk_io["read"]) / elapsed / (1024 ** 2), 2)
                result["write_mbps"] = round((io.write_bytes - _prev_disk_io["write"]) / elapsed / (1024 ** 2), 2)
        _prev_disk_io = {"read": io.read_bytes, "write": io.write_bytes}
        return result
    except Exception:
        return {"read_mbps": 0.0, "write_mbps": 0.0}


def _colorize(value: float, warn: float, crit: float, unit: str = "%") -> str:
    """根据阈值着色：绿色正常、黄色警告、红色严重。"""
    if value >= crit:
        return f"[bold red]{value}{unit}[/bold red]"
    elif value >= warn:
        return f"[bold yellow]{value}{unit}[/bold yellow]"
    else:
        return f"[green]{value}{unit}[/green]"


def _build_table() -> Table:
    """构建监控数据表格。"""
    cpu_percent = psutil.cpu_percent(interval=None)
    mem = psutil.virtual_memory()
    net_speed = _get_network_speed()
    disk_speed = _get_disk_io_speed()
    cpu_temp = _get_cpu_temp()

    cpu_warn = get_config("thresholds.cpu_percent_warn", 80)
    cpu_crit = get_config("thresholds.cpu_percent_crit", 95)
    mem_warn = get_config("thresholds.memory_percent_warn", 80)
    mem_crit = get_config("thresholds.memory_percent_crit", 95)
    temp_warn = get_config("thresholds.cpu_temp_c_warn", 75)
    temp_crit = get_config("thresholds.cpu_temp_c_crit", 90)

    table = Table(title=f"📊 实时监控  |  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", expand=True)
    table.add_column("指标", style="cyan", width=15)
    table.add_column("当前值", style="bold", width=20)
    table.add_column("详情", style="dim", width=40)

    # CPU
    table.add_row("CPU 使用率", _colorize(cpu_percent, cpu_warn, cpu_crit),
                  f"进程数: {len(psutil.pids())}  |  逻辑核心: {psutil.cpu_count(logical=True)}")

    # 内存
    table.add_row("内存使用率", _colorize(mem.percent, mem_warn, mem_crit),
                  f"已用: {mem.used / (1024**3):.1f} GB  /  总量: {mem.total / (1024**3):.1f} GB")

    # CPU 温度
    if cpu_temp is not None:
        temp_str = f"[bold red]{cpu_temp}°C[/bold red]" if cpu_temp >= temp_crit else (
            f"[bold yellow]{cpu_temp}°C[/bold yellow]" if cpu_temp >= temp_warn else f"[green]{cpu_temp}°C[/green]")
        table.add_row("CPU 温度", temp_str, f"警告线: {temp_warn}°C  |  危险线: {temp_crit}°C")
    else:
        table.add_row("CPU 温度", "[dim]N/A[/dim]", "无法获取温度数据")

    # 网络
    table.add_row("网络 (↓/↑)", f"↓ {net_speed['recv_kbps']:.1f} KB/s  ↑ {net_speed['sent_kbps']:.1f} KB/s",
                  "")

    # 磁盘IO
    table.add_row("磁盘IO (R/W)", f"R {disk_speed['read_mbps']:.2f} MB/s  W {disk_speed['write_mbps']:.2f} MB/s",
                  "")

    # 磁盘使用 (C: 或 /)
    try:
        mount = "C:\\" if is_windows() else "/"
        disk = psutil.disk_usage(mount)
        disk_warn = get_config("thresholds.disk_percent_warn", 80)
        disk_crit = get_config("thresholds.disk_percent_crit", 90)
        table.add_row("磁盘使用率",
                      _colorize(disk.percent, disk_warn, disk_crit),
                      f"{mount}  |  空闲: {disk.free / (1024**3):.1f} GB  /  总量: {disk.total / (1024**3):.1f} GB")
    except Exception:
        table.add_row("磁盘使用率", "[dim]N/A[/dim]", "")

    return table


def main(duration_minutes: int = 10, refresh_seconds: int = 3) -> None:
    """
    启动实时监控面板。

    Args:
        duration_minutes: 监控时长（分钟），0 表示持续运行直到手动退出。
        refresh_seconds: 刷新间隔（秒）。
    """
    if not RICH_AVAILABLE:
        print("需要安装 rich 库: pip install rich")
        return

    console = Console()
    console.print(Panel.fit("[bold cyan]PCHealthAgent 实时监控[/bold cyan]\n"
                           f"刷新间隔: {refresh_seconds}s | 时长: {f'{duration_minutes} 分钟' if duration_minutes > 0 else '持续运行'}\n"
                           "按 Ctrl+C 退出",
                           title="系统监控"))

    # 先采集一次初始数据以避免第一次速率为0
    _get_network_speed()
    _get_disk_io_speed()
    time.sleep(0.5)

    running = True
    start_time = time.time()

    def signal_handler(sig, frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, signal_handler)

    try:
        with Live(_build_table(), console=console, refresh_per_second=1/refresh_seconds,
                  screen=True, transient=False) as live:
            while running:
                if duration_minutes > 0 and (time.time() - start_time) >= duration_minutes * 60:
                    running = False
                    break
                live.update(_build_table())
                time.sleep(refresh_seconds)
    except Exception as e:
        console.print(f"[red]监控异常: {e}[/red]")

    console.print("\n[bold green]监控已停止。[/bold green]")
