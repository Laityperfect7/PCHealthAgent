"""
控制台报告生成：使用 rich 输出彩色诊断报告。
"""

from datetime import datetime
from typing import Any, Dict, List

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.text import Text
    from rich import box
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

# 严重级别颜色映射
SEVERITY_COLORS = {
    SEVERITY.GOOD: "green",
    SEVERITY.INFO: "cyan",
    SEVERITY.WARN: "yellow",
    SEVERITY.ERROR: "red",
}

SEVERITY_ICONS = {
    SEVERITY.GOOD: "✓",
    SEVERITY.INFO: "ℹ",
    SEVERITY.WARN: "⚠",
    SEVERITY.ERROR: "✗",
}

SEVERITY_WEIGHT = {
    SEVERITY.GOOD: 0,
    SEVERITY.INFO: 1,
    SEVERITY.WARN: 5,
    SEVERITY.ERROR: 10,
}


def _calculate_score(results: List[Dict[str, Any]]) -> int:
    """根据诊断结果计算综合评分 (0-100)。"""
    if not results:
        return 100

    total_weight = 0
    max_weight = len(results) * 10

    for r in results:
        status = r.get("status", SEVERITY.INFO)
        total_weight += SEVERITY_WEIGHT.get(status, 1)

    # 分数 = 100 - (扣分占比 * 100)
    score = max(0, 100 - int((total_weight / max_weight) * 100))
    return score


def _sort_by_severity(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """按严重级别排序：error > warn > info > good。"""
    return sorted(results, key=lambda r: SEVERITY_WEIGHT.get(r.get("status", SEVERITY.INFO), 1), reverse=True)


def _build_summary_panel(score: int, results: List[Dict[str, Any]]) -> Panel:
    """构建摘要面板。"""
    error_count = sum(1 for r in results if r.get("status") == SEVERITY.ERROR)
    warn_count = sum(1 for r in results if r.get("status") == SEVERITY.WARN)
    info_count = sum(1 for r in results if r.get("status") == SEVERITY.INFO)
    good_count = sum(1 for r in results if r.get("status") == SEVERITY.GOOD)

    score_color = "green" if score >= 80 else ("yellow" if score >= 60 else "red")
    status_text = "优秀" if score >= 80 else ("良好" if score >= 60 else ("一般" if score >= 40 else "需要关注"))

    content = (
        f"综合评分: [{score_color}][bold]{score}/100[/bold][/{score_color}] — {status_text}\n"
        f"检测项: {len(results)} 项  |  "
        f"[red]✗ {error_count} 严重[/red]  |  "
        f"[yellow]⚠ {warn_count} 警告[/yellow]  |  "
        f"[cyan]ℹ {info_count} 信息[/cyan]  |  "
        f"[green]✓ {good_count} 正常[/green]\n"
        f"平台: {'Windows' if is_windows() else 'Linux' if is_linux() else '未知'}  |  "
        f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )

    return Panel(content, title="[bold]📋 诊断摘要[/bold]", border_style=score_color, expand=False)


def _build_detail_table(results: List[Dict[str, Any]]) -> Table:
    """构建详细检测结果表格。"""
    table = Table(title="详细检测结果", box=box.ROUNDED, expand=True)
    table.add_column("#", style="dim", width=4)
    table.add_column("检测项目", style="bold", width=20)
    table.add_column("状态", width=8)
    table.add_column("结果说明", width=50)

    for idx, r in enumerate(results, 1):
        status = r.get("status", SEVERITY.INFO)
        icon = SEVERITY_ICONS.get(status, "?")
        color = SEVERITY_COLORS.get(status, "white")
        name = r.get("name", r.get("source", "未知"))
        message = r.get("message", "")

        table.add_row(str(idx), name, f"[{color}]{icon} {status.upper()}[/{color}]", message)

    return table


def _build_suggestions(suggestions: List[str]) -> Panel:
    """构建建议面板。"""
    if not suggestions:
        return Panel("[green]未发现问题，系统状态良好！[/green]", title="[bold]建议[/bold]")

    lines = []
    for idx, sug in enumerate(suggestions, 1):
        lines.append(f"{idx}. {sug}")

    return Panel("\n".join(lines), title="[bold]💡 优化建议（按优先级排序）[/bold]", border_style="yellow")


def main(results: List[Dict[str, Any]], suggestions: List[str] = None) -> str:
    """
    生成控制台彩色报告。

    Args:
        results: 诊断结果 dict 列表，每个 dict 含: name, status, message
        suggestions: 优化建议列表

    Returns:
        str: 纯文本报告（当 rich 不可用时）
    """
    if suggestions is None:
        suggestions = []

    if not RICH_AVAILABLE:
        # 降级为纯文本输出
        lines = ["=" * 60, "  PCHealthAgent 诊断报告", "=" * 60]
        score = _calculate_score(results)
        lines.append(f"综合评分: {score}/100")
        lines.append(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")
        for r in _sort_by_severity(results):
            icon = SEVERITY_ICONS.get(r.get("status", ""), "?")
            lines.append(f"  {icon} [{r.get('status', 'info').upper()}] {r.get('name', '未知')}: {r.get('message', '')}")
        if suggestions:
            lines.append("")
            lines.append("优化建议:")
            for i, s in enumerate(suggestions, 1):
                lines.append(f"  {i}. {s}")
        lines.append("=" * 60)
        return "\n".join(lines)

    console = Console()

    # 计算评分
    score = _calculate_score(results)
    sorted_results = _sort_by_severity(results)

    # 输出报告
    console.print()
    console.print(Panel("[bold cyan]PCHealthAgent 电脑健康诊断报告[/bold cyan]", expand=False))
    console.print(_build_summary_panel(score, results))
    console.print()
    console.print(_build_detail_table(sorted_results))
    console.print()
    console.print(_build_suggestions(suggestions))
    console.print()

    return ""
