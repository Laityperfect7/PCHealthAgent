"""
网络连通性诊断：Ping 测试、DNS 解析、网络接口信息
"""

import subprocess
import socket
from typing import Any, Dict, List

import psutil

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config


PING_TARGETS = ["1.1.1.1", "8.8.8.8"]
DNS_TEST_HOSTS = ["www.baidu.com", "www.google.com"]


def _ping_host(host: str, timeout: int = 5) -> Dict[str, Any]:
    """跨平台 Ping 测试"""
    if is_windows():
        cmd = ["ping", "-n", "1", "-w", str(timeout * 1000), host]
    else:
        cmd = ["ping", "-c", "1", "-W", str(timeout), host]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 2)
        success = result.returncode == 0
        # 提取延迟
        import re
        if is_windows():
            match = re.search(r"时间[=<]\s*(\d+)ms", result.stdout)
            if match:
                latency_ms = int(match.group(1))
            else:
                match = re.search(r"time[=<]\s*(\d+)ms", result.stdout)
                latency_ms = int(match.group(1)) if match else None
        else:
            match = re.search(r"time=(\d+\.?\d*)\s*ms", result.stdout)
            latency_ms = float(match.group(1)) if match else None
        return {"host": host, "reachable": success, "latency_ms": latency_ms}
    except Exception as e:
        return {"host": host, "reachable": False, "latency_ms": None, "error": str(e)}


def _test_dns(host: str) -> Dict[str, Any]:
    """DNS 解析测试"""
    try:
        import time
        start = time.time()
        ip = socket.gethostbyname(host)
        elapsed_ms = round((time.time() - start) * 1000, 1)
        return {"host": host, "resolved_ip": ip, "resolve_ms": elapsed_ms}
    except Exception as e:
        return {"host": host, "resolved_ip": None, "error": str(e)}


def check_network() -> Dict[str, Any]:
    """
    检查网络连通性（Ping、DNS、接口状态）。

    Returns:
        dict: {"status": ..., "message": ..., "details": {"ping_results": ..., "dns_results": ..., "interfaces": [...]}}
    """
    details: Dict[str, Any] = {}

    # --- Ping 测试 ---
    ping_results: List[Dict[str, Any]] = []
    for host in PING_TARGETS:
        ping_results.append(_ping_host(host))
    details["ping_results"] = ping_results

    # --- DNS 解析测试 ---
    dns_results: List[Dict[str, Any]] = []
    for host in DNS_TEST_HOSTS:
        dns_results.append(_test_dns(host))
    details["dns_results"] = dns_results

    # --- 网络接口信息 ---
    interfaces: List[Dict[str, Any]] = []
    try:
        net_stats = psutil.net_if_stats()
        net_addrs = psutil.net_if_addrs()
        for iface_name, stats in net_stats.items():
            addrs = net_addrs.get(iface_name, [])
            ipv4 = next((a.address for a in addrs if a.family == socket.AF_INET), None)
            ipv6 = next((a.address for a in addrs if a.family == socket.AF_INET6), None)
            interfaces.append({
                "name": iface_name,
                "is_up": stats.isup,
                "speed_mbps": stats.speed,
                "ipv4": ipv4,
                "ipv6": ipv6,
            })
    except Exception:
        pass
    details["interfaces"] = interfaces

    # --- 判断状态 ---
    reachable_count = sum(1 for r in ping_results if r["reachable"])
    dns_ok = all(r.get("resolved_ip") is not None for r in dns_results)
    active_ifaces = [i for i in interfaces if i["is_up"]]

    status = SEVERITY.GOOD
    messages = []

    if reachable_count == 0:
        status = SEVERITY.ERROR
        messages.append("所有 Ping 目标不可达，可能存在网络连接问题")
    elif reachable_count < len(PING_TARGETS):
        status = SEVERITY.WARN
        messages.append(f"部分 Ping 目标不可达 ({reachable_count}/{len(PING_TARGETS)})")

    if not dns_ok:
        if status != SEVERITY.ERROR:
            status = SEVERITY.WARN
        failed = [r["host"] for r in dns_results if not r.get("resolved_ip")]
        messages.append(f"DNS 解析失败: {', '.join(failed)}")

    if not active_ifaces:
        status = SEVERITY.ERROR
        messages.append("没有活动的网络接口")

    if not messages:
        messages.append("网络连通性正常")

    return {
        "status": status,
        "message": "；".join(messages),
        "details": details,
    }
