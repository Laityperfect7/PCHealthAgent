"""
CLI 入口 — 使用 Click 框架提供命令行接口。
命令: scan, junk, clean, monitor, report, repair, schedule
"""

import json
import sys
from datetime import datetime
from typing import Any, Dict, List

import click

# 强制 UTF-8 输出（解决 Windows 终端 GBK 编码无法显示 emoji 的问题）
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config, get_report_dir

# 尝试导入 rich 用于彩色输出
try:
    from rich.console import Console
    from rich.panel import Panel
    console = Console()
except ImportError:
    console = None
    Panel = None


def _print_header(text: str) -> None:
    """打印彩色标题。"""
    if console:
        console.print(f"\n[bold cyan]{'=' * 60}[/bold cyan]")
        console.print(f"[bold cyan]  {text}[/bold cyan]")
        console.print(f"[bold cyan]{'=' * 60}[/bold cyan]\n")
    else:
        print(f"\n{'=' * 60}\n  {text}\n{'=' * 60}\n")


def _run_all_diagnostics(quick: bool = False) -> List[Dict[str, Any]]:
    """运行所有诊断模块，返回结果列表。"""
    results: List[Dict[str, Any]] = []

    # 系统信息
    try:
        from pchealth.diagnostics.system_info import get_system_info
        r = get_system_info()
        r["name"] = "系统信息"
        r["source"] = "system_info"
        results.append(r)
    except Exception as e:
        results.append({"name": "系统信息", "status": SEVERITY.ERROR, "message": f"诊断失败: {e}", "source": "system_info"})

    # 磁盘健康
    try:
        from pchealth.diagnostics.disk_health import check_disk_health
        r = check_disk_health()
        r["name"] = "磁盘健康"
        r["source"] = "disk_health"
        results.append(r)
    except Exception as e:
        results.append({"name": "磁盘健康", "status": SEVERITY.ERROR, "message": f"诊断失败: {e}", "source": "disk_health"})

    # 事件日志
    try:
        from pchealth.diagnostics.event_log import check_event_log
        r = check_event_log()
        r["name"] = "系统事件日志"
        r["source"] = "event_log"
        results.append(r)
    except Exception as e:
        results.append({"name": "系统事件日志", "status": SEVERITY.ERROR, "message": f"诊断失败: {e}", "source": "event_log"})

    # 网络连通性
    try:
        from pchealth.diagnostics.network import check_network
        r = check_network()
        r["name"] = "网络连通性"
        r["source"] = "network"
        results.append(r)
    except Exception as e:
        results.append({"name": "网络连通性", "status": SEVERITY.ERROR, "message": f"诊断失败: {e}", "source": "network"})

    # 垃圾扫描
    if not quick:
        try:
            from pchealth.scanner import junk_scanner
            if hasattr(junk_scanner, 'main'):
                r = junk_scanner.main()
                r["name"] = "垃圾文件扫描"
                r["source"] = "junk_scanner"
                results.append(r)
        except Exception as e:
            results.append({"name": "垃圾文件扫描", "status": SEVERITY.INFO, "message": f"扫描跳过: {e}", "source": "junk_scanner"})

    # 启动项检查
    try:
        from pchealth.repair.startup_optimize import main as startup_check
        r = startup_check()
        suggest_count = r.get("suggest_disable_count", 0)
        total = r.get("total", 0)
        status = SEVERITY.WARN if suggest_count > 0 else SEVERITY.GOOD
        results.append({
            "name": "启动项优化",
            "status": status,
            "message": f"共 {total} 项启动项，建议禁用 {suggest_count} 项",
            "details": r,
            "source": "startup_optimize",
        })
    except Exception as e:
        results.append({"name": "启动项优化", "status": SEVERITY.INFO, "message": f"检查跳过: {e}", "source": "startup_optimize"})

    return results


def _generate_suggestions(results: List[Dict[str, Any]]) -> List[str]:
    """根据诊断结果生成优化建议。"""
    suggestions: List[str] = []

    for r in results:
        status = r.get("status", SEVERITY.INFO)
        if status == SEVERITY.ERROR:
            name = r.get("name", "未知")
            msg = r.get("message", "")
            suggestions.append(f"严重 — {name}: {msg}")

    if is_windows():
        suggestions.append("定期运行 sfc /scannow 检查系统文件完整性")
    elif is_linux():
        suggestions.append("定期运行 sudo apt update && sudo apt upgrade 保持系统更新")

    # 去重并限制数量
    seen = set()
    unique = []
    for s in suggestions:
        if s not in seen:
            seen.add(s)
            unique.append(s)

    return unique[:15]


# =============================================
# CLI 命令定义
# =============================================

@click.group()
def main():
    """PCHealthAgent — 全方位电脑健康筛查/诊断/修复助手"""
    pass


@main.command("scan")
@click.option("--quick", is_flag=True, help="快速扫描（跳过耗时项目）")
@click.option("--output", "-o", default=None, help="报告输出路径")
def scan_command(quick: bool, output: str):
    """运行全面系统诊断扫描。"""
    _print_header("PCHealthAgent 系统诊断扫描")

    if console:
        console.print("[yellow]正在运行诊断检查，请稍候...[/yellow]\n")
    else:
        print("正在运行诊断检查，请稍候...\n")

    results = _run_all_diagnostics(quick=quick)
    suggestions = _generate_suggestions(results)

    # 输出报告
    if output:
        from pchealth.reporter.html_report import main as gen_html
        html_path = gen_html(results=results, output_path=output, suggestions=suggestions)
        if console:
            console.print(f"[green]报告已保存到: {html_path}[/green]")
        else:
            print(f"报告已保存到: {html_path}")
    else:
        from pchealth.reporter.console import main as console_report
        console_report(results=results, suggestions=suggestions)


@main.command("junk")
@click.option("--category", "-c", multiple=True, help="指定扫描类别 (temp/cache/logs/downloads/recycle/updates/shortcuts)")
@click.option("--min-age", type=int, default=7, help="最小文件年龄（天）")
def junk_command(category: tuple, min_age: int):
    """扫描垃圾文件。"""
    _print_header("PCHealthAgent 垃圾文件扫描")

    categories = list(category) if category else None
    min_file_age = min_age

    if console:
        console.print(f"扫描类别: {', '.join(categories) if categories else '全部'}")
        console.print(f"最小文件年龄: {min_file_age} 天\n")
        console.print("[yellow]正在扫描中...[/yellow]\n")
    else:
        print(f"扫描类别: {', '.join(categories) if categories else '全部'}")
        print(f"最小文件年龄: {min_file_age} 天\n")

    try:
        from pchealth.scanner import junk_scanner
        if hasattr(junk_scanner, 'main'):
            result = junk_scanner.main(categories=categories, min_age_days=min_file_age)
            if isinstance(result, dict):
                total = result.get("total_count", result.get("total", 0))
                total_size = result.get("total_size_mb", result.get("total_size", 0))
                if console:
                    console.print(f"发现 [bold yellow]{total}[/bold yellow] 个垃圾文件/目录，"
                                  f"共约 [bold yellow]{total_size:.1f} MB[/bold yellow]")
                else:
                    print(f"发现 {total} 个垃圾文件/目录，共约 {total_size:.1f} MB")
        else:
            if console:
                console.print("[yellow]垃圾扫描模块尚未实现[/yellow]")
            else:
                print("垃圾扫描模块尚未实现")
    except ImportError:
        if console:
            console.print("[yellow]垃圾扫描模块尚未实现[/yellow]")
        else:
            print("垃圾扫描模块尚未实现")
    except Exception as e:
        if console:
            console.print(f"[red]扫描出错: {e}[/red]")
        else:
            print(f"扫描出错: {e}")


@main.command("clean")
@click.option("--dry-run", is_flag=True, help="仅预览，不删除")
@click.option("--auto-safe", is_flag=True, help="自动清理安全类别")
def clean_command(dry_run: bool, auto_safe: bool):
    """清理垃圾文件。"""
    _print_header("PCHealthAgent 垃圾清理")

    if dry_run:
        msg = "预览模式 — 不会删除任何文件"
        if console:
            console.print(f"[cyan]{msg}[/cyan]\n")
        else:
            print(f"{msg}\n")

    try:
        from pchealth.scanner import junk_scanner
        if hasattr(junk_scanner, 'clean'):
            result = junk_scanner.clean(dry_run=dry_run, auto_safe=auto_safe)
            if isinstance(result, dict):
                cleaned = result.get("cleaned_count", result.get("cleaned", 0))
                freed = result.get("freed_mb", result.get("freed", 0))
                if dry_run:
                    if console:
                        console.print(f"预览: 可清理 [bold yellow]{cleaned}[/bold yellow] 项，"
                                      f"释放约 [bold yellow]{freed:.1f} MB[/bold yellow]")
                    else:
                        print(f"预览: 可清理 {cleaned} 项，释放约 {freed:.1f} MB")
                else:
                    if console:
                        console.print(f"[green]已清理 {cleaned} 项，释放 {freed:.1f} MB[/green]")
                    else:
                        print(f"已清理 {cleaned} 项，释放 {freed:.1f} MB")
        else:
            if console:
                console.print("[yellow]垃圾清理模块尚未实现[/yellow]")
            else:
                print("垃圾清理模块尚未实现")
    except ImportError:
        if console:
            console.print("[yellow]垃圾清理模块尚未实现[/yellow]")
        else:
            print("垃圾清理模块尚未实现")
    except Exception as e:
        if console:
            console.print(f"[red]清理出错: {e}[/red]")
        else:
            print(f"清理出错: {e}")


@main.command("monitor")
@click.option("--duration", "-d", type=int, default=10, help="监控时长（分钟），0 表示持续运行")
@click.option("--refresh", "-r", type=int, default=3, help="刷新间隔（秒）")
def monitor_command(duration: int, refresh: int):
    """启动实时监控面板。"""
    from pchealth.monitor.live import main as live_monitor

    if duration == 0:
        if console:
            console.print("[yellow]持续监控模式，按 Ctrl+C 退出[/yellow]")
        else:
            print("持续监控模式，按 Ctrl+C 退出")

    try:
        live_monitor(duration_minutes=duration, refresh_seconds=refresh)
    except KeyboardInterrupt:
        if console:
            console.print("\n[green]监控已退出[/green]")
        else:
            print("\n监控已退出")


@main.command("report")
@click.option("--format", "-f", type=click.Choice(["console", "html", "json"]), default="console", help="报告格式")
@click.option("--output", "-o", default=None, help="输出路径")
def report_command(format: str, output: str):
    """生成诊断报告。"""
    _print_header("PCHealthAgent 诊断报告")

    # 运行诊断
    if console:
        console.print("[yellow]正在收集诊断数据...[/yellow]\n")
    else:
        print("正在收集诊断数据...\n")

    results = _run_all_diagnostics(quick=False)
    suggestions = _generate_suggestions(results)

    if format == "json":
        report_data = {
            "timestamp": datetime.now().isoformat(),
            "platform": "windows" if is_windows() else "linux" if is_linux() else "unknown",
            "results": results,
            "suggestions": suggestions,
        }
        json_str = json.dumps(report_data, ensure_ascii=False, indent=2, default=str)
        if output:
            with open(output, "w", encoding="utf-8") as f:
                f.write(json_str)
            if console:
                console.print(f"[green]JSON 报告已保存到: {output}[/green]")
            else:
                print(f"JSON 报告已保存到: {output}")
        else:
            print(json_str)

    elif format == "html":
        from pchealth.reporter.html_report import main as gen_html
        html_path = gen_html(results=results, output_path=output, suggestions=suggestions)
        if console:
            console.print(f"[green]HTML 报告已保存到: {html_path}[/green]")
        else:
            print(f"HTML 报告已保存到: {html_path}")

    else:
        from pchealth.reporter.console import main as console_report
        console_report(results=results, suggestions=suggestions)


@main.command("repair")
@click.option("--component", "-c", multiple=True,
              type=click.Choice(["sfc", "dism", "chkdsk", "startup", "all"]),
              help="指定修复组件")
def repair_command(component: tuple):
    """运行系统修复工具。"""
    components = list(component) if component else ["all"]
    _print_header("PCHealthAgent 系统修复")

    if "all" in components:
        components = ["sfc", "dism", "chkdsk", "startup"]

    for comp in components:
        if console:
            console.print(f"\n[bold]执行修复: {comp}[/bold]")
        else:
            print(f"\n执行修复: {comp}")

        if comp == "sfc" or comp == "dism":
            try:
                from pchealth.repair.system_files import main as repair_main
                result = repair_main(action=comp)
                output_text = result.get("output", "")
                success = result.get("success", False)
                if console:
                    console.print(output_text[:1000])
                    if success:
                        console.print(f"[green]{comp} 修复成功[/green]")
                    else:
                        console.print(f"[red]{comp} 修复失败[/red]")
                else:
                    print(output_text[:1000])
            except Exception as e:
                if console:
                    console.print(f"[red]{comp} 修复异常: {e}[/red]")
                else:
                    print(f"{comp} 修复异常: {e}")

        elif comp == "chkdsk":
            try:
                from pchealth.repair.disk_check import main as disk_main
                result = disk_main(auto_confirm=False)
                output_text = result.get("output", "")
                suggestions = result.get("suggestions", [])
                if console:
                    console.print(output_text[:1000])
                    for s in suggestions:
                        console.print(f"  [yellow]建议: {s}[/yellow]")
                else:
                    print(output_text[:1000])
                    for s in suggestions:
                        print(f"  建议: {s}")
            except Exception as e:
                if console:
                    console.print(f"[red]chkdsk 异常: {e}[/red]")
                else:
                    print(f"chkdsk 异常: {e}")

        elif comp == "startup":
            try:
                from pchealth.repair.startup_optimize import main as startup_main
                result = startup_main()
                items = result.get("items", [])
                suggest_count = result.get("can_disable_count", 0)
                total = result.get("startup_count", 0)
                if console:
                    console.print(f"启动项总数: {total}，建议禁用: [yellow]{suggest_count}[/yellow]")
                    for item in items:
                        if item.get("can_disable"):
                            console.print(f"  [yellow]建议禁用[/yellow] — {item['name']} ({item.get('source', '未知')})")
                else:
                    print(f"启动项总数: {total}，建议禁用: {suggest_count}")
                    for item in items:
                        if item.get("can_disable"):
                            print(f"  建议禁用 — {item['name']} ({item.get('source', '未知')})")
            except Exception as e:
                if console:
                    console.print(f"[red]启动项检查异常: {e}[/red]")
                else:
                    print(f"启动项检查异常: {e}")

    if console:
        console.print("\n[green]修复操作完成[/green]")
    else:
        print("\n修复操作完成")


@main.command("schedule")
@click.option("--install", is_flag=True, help="安装定时任务")
@click.option("--uninstall", is_flag=True, help="卸载定时任务")
@click.option("--interval", type=int, default=4, help="快检间隔（小时）")
def schedule_command(install: bool, uninstall: bool, interval: int):
    """管理定时扫描任务。"""
    _print_header("PCHealthAgent 定时任务管理")

    if install:
        if is_windows():
            from pchealth.scheduler.windows import install_schedule
            result = install_schedule(quick_scan_hours=interval)
        elif is_linux():
            from pchealth.scheduler.linux import install_schedule
            result = install_schedule(quick_scan_hours=interval)
        else:
            result = {"success": False, "output": "当前平台不支持定时任务。"}

        if console:
            if result["success"]:
                console.print(f"[green]{result['output']}[/green]")
            else:
                console.print(f"[red]{result['output']}[/red]")
        else:
            print(result["output"])

    elif uninstall:
        if is_windows():
            from pchealth.scheduler.windows import uninstall_schedule
            result = uninstall_schedule()
        elif is_linux():
            from pchealth.scheduler.linux import uninstall_schedule
            result = uninstall_schedule()
        else:
            result = {"success": False, "output": "当前平台不支持定时任务。"}

        if console:
            if result["success"]:
                console.print(f"[green]{result['output']}[/green]")
            else:
                console.print(f"[red]{result['output']}[/red]")
        else:
            print(result["output"])

    else:
        if console:
            console.print("[yellow]请使用 --install 安装或 --uninstall 卸载定时任务[/yellow]")
            console.print(f"  pchealth schedule --install --interval {interval}")
            console.print("  pchealth schedule --uninstall")
        else:
            print("请使用 --install 安装或 --uninstall 卸载定时任务")


@main.command("analyze")
@click.option("--provider", "-p", type=click.Choice(["claude", "openai", "deepseek"]), default=None, help="LLM 提供商")
@click.option("--api-key", default=None, help="API Key (也可设环境变量或 config)")
def analyze_command(provider: str, api_key: str):
    """AI 智能分析 — 对最近的诊断结果做深度解读"""
    _print_header("PCHealthAgent AI 智能分析")
    if console:
        console.print("[yellow]正在运行诊断并发送给 AI 分析...[/yellow]\n")
    else:
        print("正在运行诊断并发送给 AI 分析...\n")

    results = _run_all_diagnostics(quick=True)
    from pchealth.ai import analyze
    ai_result = analyze(results, provider=provider, api_key=api_key)

    if ai_result["success"]:
        if console and Panel:
            console.print(Panel(ai_result["analysis"], title=f"[bold green]AI 分析结果 ({ai_result['provider']}/{ai_result['model']})[/bold green]", border_style="green"))
        else:
            print(f"\n{'='*60}\nAI 分析结果 ({ai_result['provider']})\n{'='*60}\n")
            print(ai_result["analysis"])
    else:
        if console:
            console.print(f"[red]AI 分析失败: {ai_result['error']}[/red]")
        else:
            print(f"AI 分析失败: {ai_result['error']}")


@main.command("web")
@click.option("--port", "-p", type=int, default=5000, help="Web 服务端口 (默认 5000)")
@click.option("--host", default="127.0.0.1", help="绑定地址 (默认 127.0.0.1)")
@click.option("--no-open", is_flag=True, help="不自动打开浏览器")
def web_command(port: int, host: str, no_open: bool):
    """启动 Web 管理面板"""
    _print_header("PCHealthAgent Web 管理面板")
    from pchealth.web.app import start_server
    start_server(host=host, port=port, open_browser=not no_open)


if __name__ == "__main__":
    main()
