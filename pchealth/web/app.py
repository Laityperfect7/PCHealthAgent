"""
Flask Web 管理面板 — API 路由 + 启动逻辑
启动: python -m pchealth web
"""

import json
import os
import sys
import threading
import webbrowser
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file

from pchealth.constants import is_windows, is_linux, get_platform_name
from pchealth.config import get_config

app = Flask(__name__, template_folder="templates")


# =============================================
# 页面路由
# =============================================
@app.route("/")
def index():
    """主页面"""
    return render_template("index.html", platform=get_platform_name())


# =============================================
# API — 诊断扫描
# =============================================
@app.route("/api/scan")
def api_scan():
    """运行全诊断扫描"""
    results = []
    modules = [
        ("system_info", "get_system_info", "系统信息", "system"),
        ("disk_health", "check_disk_health", "硬盘健康", "disk"),
        ("event_log", "check_event_log", "事件日志", "event"),
        ("network", "check_network", "网络连通", "network"),
        ("temperature", "check_temperature", "温度检测", "temp"),
        ("gpu_driver", "check_gpu_driver", "显卡驱动", "gpu"),
        ("startup", "check_startup", "启动项", "startup"),
        ("updates", "check_updates", "系统更新", "updates"),
    ]
    for mod_name, func_name, display_name, category in modules:
        try:
            import importlib
            mod = importlib.import_module(f"pchealth.diagnostics.{mod_name}")
            func = getattr(mod, func_name, None)
            if func is None:
                func = getattr(mod, "main", None)
            if func:
                r = func()
                r["display_name"] = display_name
                r["category"] = category
                results.append(r)
        except Exception as e:
            results.append({"display_name": display_name, "status": "error", "message": str(e), "category": category})
    return jsonify(results)


# =============================================
# API — 垃圾扫描
# =============================================
@app.route("/api/junk")
def api_junk():
    """扫描垃圾文件"""
    all_results = []
    scanners = [
        ("temp_files", "scan_temp_files", "临时文件"),
        ("cache_files", "scan_cache_files", "缓存文件"),
        ("log_files", "scan_log_files", "日志文件"),
        ("download_junk", "scan_download_junk", "下载目录"),
        ("recycle_bin", "scan_recycle_bin", "回收站"),
        ("old_updates", "scan_old_updates", "旧更新缓存"),
        ("broken_links", "scan_broken_links", "失效快捷方式"),
    ]
    total_count = 0
    total_size = 0
    for mod_name, func_name, display_name in scanners:
        try:
            import importlib
            mod = importlib.import_module(f"pchealth.scanner.{mod_name}")
            func = getattr(mod, func_name)
            r = func()
            r["display_name"] = display_name
            all_results.append(r)
            total_count += r.get("total_count", 0)
            total_size += r.get("total_size_bytes", 0)
        except Exception as e:
            all_results.append({"display_name": display_name, "total_count": 0, "total_size_bytes": 0, "error": str(e)})
    return jsonify({"categories": all_results, "total_count": total_count, "total_size_bytes": total_size})


# =============================================
# API — 清理
# =============================================
@app.route("/api/clean", methods=["POST"])
def api_clean():
    """清理垃圾文件"""
    data = request.get_json() or {}
    dry_run = data.get("dry_run", True)
    auto_safe = data.get("auto_safe", False)

    cleaned = 0
    freed = 0
    import importlib
    import os as _os

    safe_scanners = [
        ("temp_files", "scan_temp_files"),
        ("recycle_bin", "scan_recycle_bin"),
        ("cache_files", "scan_cache_files"),
        ("log_files", "scan_log_files"),
        ("old_updates", "scan_old_updates"),
    ]

    for mod_name, func_name in safe_scanners:
        try:
            mod = importlib.import_module(f"pchealth.scanner.{mod_name}")
            func = getattr(mod, func_name)
            r = func()
            for f in r.get("files", []):
                if f.get("safe_to_delete") and auto_safe:
                    try:
                        if not dry_run:
                            Path(f["path"]).unlink(missing_ok=True)
                        cleaned += 1
                        freed += f.get("size_bytes", 0)
                    except OSError:
                        pass
        except Exception:
            pass

    return jsonify({
        "cleaned_count": cleaned,
        "freed_bytes": freed,
        "freed_mb": round(freed / (1024 * 1024), 2),
        "dry_run": dry_run,
    })


# =============================================
# API — 实时监控
# =============================================
@app.route("/api/monitor")
def api_monitor():
    """获取实时监控数据快照"""
    import psutil
    from datetime import datetime

    cpu = psutil.cpu_percent(interval=0.5)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    net = psutil.net_io_counters()
    now = datetime.now()

    # 温度
    cpu_temp = None
    try:
        if is_windows():
            from pchealth.diagnostics.temperature import check_temperature
            t = check_temperature()
            cpu_temp = t.get("details", {}).get("cpu_temp_c")
    except Exception:
        pass

    return jsonify({
        "timestamp": now.strftime("%H:%M:%S"),
        "cpu_percent": cpu,
        "memory": {
            "total_gb": round(mem.total / (1024**3), 1),
            "used_gb": round(mem.used / (1024**3), 1),
            "percent": mem.percent,
        },
        "disk": {
            "total_gb": round(disk.total / (1024**3), 1),
            "used_gb": round(disk.used / (1024**3), 1),
            "percent": disk.percent,
        },
        "network": {
            "sent_mb": round(net.bytes_sent / (1024**2), 1),
            "recv_mb": round(net.bytes_recv / (1024**2), 1),
        },
        "temperature": {"cpu": cpu_temp},
    })


# =============================================
# API — 修复
# =============================================
@app.route("/api/repair/<component>")
def api_repair(component: str):
    """运行指定修复组件"""
    result = {"success": False, "output": "未知组件", "component": component}
    try:
        if component in ("sfc", "dism"):
            from pchealth.repair.system_files import main as repair_main
            result = repair_main(action=component)
        elif component == "chkdsk":
            from pchealth.repair.disk_check import main as disk_main
            result = disk_main()
        elif component == "startup":
            from pchealth.repair.startup_optimize import main as startup_main
            result = startup_main()
    except Exception as e:
        result["output"] = str(e)
    return jsonify(result)


# =============================================
# API — 报告
# =============================================
@app.route("/api/report")
def api_report():
    """生成报告"""
    fmt = request.args.get("format", "json")
    results = []
    # Quick scan for report
    import importlib
    for mod_name, func_name in [
        ("system_info", "get_system_info"),
        ("disk_health", "check_disk_health"),
        ("event_log", "check_event_log"),
        ("gpu_driver", "check_gpu_driver"),
    ]:
        try:
            mod = importlib.import_module(f"pchealth.diagnostics.{mod_name}")
            func = getattr(mod, func_name)
            results.append(func())
        except Exception:
            pass

    if fmt == "html":
        from pchealth.reporter.html_report import main as gen_html
        path = gen_html(results, suggestions=[])
        return send_file(path, mimetype="text/html")
    else:
        return jsonify(results)


# =============================================
# API — 定时任务
# =============================================
@app.route("/api/schedule/status")
def api_schedule_status():
    """查看定时任务状态"""
    if is_windows():
        try:
            import subprocess
            output = subprocess.check_output(
                ["schtasks", "/Query", "/FO", "CSV", "/NH"],
                timeout=10, encoding="utf-8", errors="ignore"
            )
            quick = "PCHealthAgent_QuickScan" in output
            full = "PCHealthAgent_FullScan" in output
            return jsonify({"PCHealthAgent_QuickScan": quick, "PCHealthAgent_FullScan": full})
        except Exception:
            pass
    return jsonify({"status": "unsupported"})


@app.route("/api/schedule/install", methods=["POST"])
def api_schedule_install():
    """安装定时任务"""
    data = request.get_json() or {}
    interval = data.get("interval", 4)
    if is_windows():
        from pchealth.scheduler.windows import install_schedule
        result = install_schedule(quick_scan_hours=interval)
        if isinstance(result, dict):
            return jsonify({"success": result.get("success", False), "message": result.get("output", str(result))})
        ok, msg = result
    elif is_linux():
        from pchealth.scheduler.linux import install_schedule
        result = install_schedule(quick_scan_hours=interval)
        if isinstance(result, dict):
            return jsonify({"success": result.get("success", False), "message": result.get("output", str(result))})
        ok, msg = result
    else:
        ok, msg = False, "平台不支持"
    return jsonify({"success": ok, "message": msg})


@app.route("/api/schedule/uninstall", methods=["POST"])
def api_schedule_uninstall():
    """卸载定时任务"""
    if is_windows():
        from pchealth.scheduler.windows import uninstall_schedule
        result = uninstall_schedule()
        if isinstance(result, dict):
            return jsonify({"success": result.get("success", False), "message": result.get("output", str(result))})
        ok, msg = result
    elif is_linux():
        from pchealth.scheduler.linux import uninstall_schedule
        result = uninstall_schedule()
        if isinstance(result, dict):
            return jsonify({"success": result.get("success", False), "message": result.get("output", str(result))})
        ok, msg = result
    else:
        ok, msg = False, "平台不支持"
    return jsonify({"success": ok, "message": msg})


# =============================================
# API — AI 分析
# =============================================
@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    """AI 智能分析"""
    data = request.get_json() or {}
    provider = data.get("provider")
    api_key = data.get("api_key")

    # 运行诊断
    results = []
    import importlib
    for mod_name, func_name in [
        ("system_info", "get_system_info"),
        ("disk_health", "check_disk_health"),
        ("event_log", "check_event_log"),
        ("network", "check_network"),
        ("gpu_driver", "check_gpu_driver"),
        ("startup", "check_startup"),
    ]:
        try:
            mod = importlib.import_module(f"pchealth.diagnostics.{mod_name}")
            func = getattr(mod, func_name)
            results.append(func())
        except Exception:
            pass

    from pchealth.ai import analyze
    ai_result = analyze(results, provider=provider, api_key=api_key)
    return jsonify(ai_result)


# =============================================
# 启动入口
# =============================================
def start_server(host: str = "127.0.0.1", port: int = 5000, open_browser: bool = True):
    """启动 Flask Web 服务器"""
    url = f"http://{host}:{port}"
    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    import logging
    log = logging.getLogger("werkzeug")
    log.setLevel(logging.WARNING)

    print(f"\n  PCHealthAgent Web Panel started", flush=True)
    print(f"  URL: {url}", flush=True)
    print(f"  Press Ctrl+C to stop\n", flush=True)

    app.run(host=host, port=port, debug=False, threaded=True)
