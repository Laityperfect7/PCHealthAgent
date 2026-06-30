"""
HTML 报告生成：生成完整的深色主题 .html 健康报告。
包含摘要卡片、详细检测表、垃圾文件清单、趋势图预留位置。
"""

import json
from datetime import datetime
from typing import Any, Dict, List

from pchealth.constants import is_windows, is_linux, SEVERITY
from pchealth.config import get_config

# 严重级别 -> CSS class
STATUS_CSS_CLASS = {
    SEVERITY.GOOD: "status-good",
    SEVERITY.INFO: "status-info",
    SEVERITY.WARN: "status-warn",
    SEVERITY.ERROR: "status-error",
}

STATUS_LABELS = {
    SEVERITY.GOOD: "正常",
    SEVERITY.INFO: "信息",
    SEVERITY.WARN: "警告",
    SEVERITY.ERROR: "严重",
}

STATUS_WEIGHT = {
    SEVERITY.GOOD: 0,
    SEVERITY.INFO: 1,
    SEVERITY.WARN: 5,
    SEVERITY.ERROR: 10,
}


_CSS = """
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
    background: #0d1117; color: #c9d1d9; line-height: 1.6;
    max-width: 960px; margin: 0 auto; padding: 20px;
}
.header {
    text-align: center; padding: 30px 0; border-bottom: 2px solid #30363d; margin-bottom: 30px;
}
.header h1 { font-size: 2em; color: #58a6ff; margin-bottom: 8px; }
.header .subtitle { color: #8b949e; font-size: 0.95em; }
.summary-cards {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 16px; margin-bottom: 30px;
}
.card {
    background: #161b22; border: 1px solid #30363d; border-radius: 8px;
    padding: 20px; text-align: center;
}
.card .value { font-size: 2.4em; font-weight: bold; }
.card .label { color: #8b949e; font-size: 0.9em; margin-top: 4px; }
.card.score .value { color: #58a6ff; }
.card.error .value { color: #f85149; }
.card.warn .value { color: #d2991d; }
.card.good .value { color: #3fb950; }
table {
    width: 100%; border-collapse: collapse; margin-bottom: 30px;
    background: #161b22; border: 1px solid #30363d; border-radius: 8px; overflow: hidden;
}
thead { background: #21262d; }
th, td { padding: 12px 16px; text-align: left; border-bottom: 1px solid #30363d; }
th { color: #8b949e; font-weight: 600; font-size: 0.9em; text-transform: uppercase; }
.status-badge {
    display: inline-block; padding: 2px 10px; border-radius: 12px;
    font-size: 0.85em; font-weight: 600;
}
.status-good { background: rgba(63,185,80,0.15); color: #3fb950; }
.status-info { background: rgba(88,166,255,0.15); color: #58a6ff; }
.status-warn { background: rgba(210,153,29,0.15); color: #d2991d; }
.status-error { background: rgba(248,81,73,0.15); color: #f85149; }
.junk-list { margin-bottom: 30px; }
.junk-item {
    display: flex; justify-content: space-between; align-items: center;
    padding: 10px 16px; background: #161b22; border: 1px solid #30363d;
    border-radius: 6px; margin-bottom: 8px;
}
.junk-item .size { color: #f85149; font-weight: 600; }
.chart-placeholder {
    background: #161b22; border: 1px dashed #30363d; border-radius: 8px;
    padding: 60px 20px; text-align: center; color: #484f58; margin-bottom: 30px;
}
.chart-placeholder .icon { font-size: 3em; margin-bottom: 12px; }
.footer {
    text-align: center; color: #484f58; font-size: 0.8em;
    padding-top: 20px; border-top: 2px solid #30363d; margin-top: 30px;
}
.garbage-section h2 { margin-bottom: 16px; color: #f0883e; }
@media (max-width: 600px) {
    body { padding: 10px; }
    .summary-cards { grid-template-columns: 1fr 1fr; }
    th, td { padding: 8px 10px; font-size: 0.85em; }
}
"""


def _calculate_score(results: List[Dict[str, Any]]) -> int:
    if not results:
        return 100
    total = sum(STATUS_WEIGHT.get(r.get("status", SEVERITY.INFO), 1) for r in results)
    return max(0, 100 - int((total / (len(results) * 10)) * 100))


def _summary_cards(score: int, results: List[Dict[str, Any]]) -> str:
    error_count = sum(1 for r in results if r.get("status") == SEVERITY.ERROR)
    warn_count = sum(1 for r in results if r.get("status") == SEVERITY.WARN)
    good_count = sum(1 for r in results if r.get("status") == SEVERITY.GOOD)

    score_label = "优秀" if score >= 80 else ("良好" if score >= 60 else ("一般" if score >= 40 else "需关注"))
    return f"""
<div class="summary-cards">
    <div class="card score"><div class="value">{score}</div><div class="label">综合评分 — {score_label}</div></div>
    <div class="card error"><div class="value">{error_count}</div><div class="label">严重问题</div></div>
    <div class="card warn"><div class="value">{warn_count}</div><div class="label">警告</div></div>
    <div class="card good"><div class="value">{good_count}</div><div class="label">正常项</div></div>
</div>"""


def _detail_table(results: List[Dict[str, Any]]) -> str:
    sorted_results = sorted(results, key=lambda r: STATUS_WEIGHT.get(r.get("status", SEVERITY.INFO), 1), reverse=True)
    rows = ""
    for idx, r in enumerate(sorted_results, 1):
        status = r.get("status", SEVERITY.INFO)
        css_cls = STATUS_CSS_CLASS.get(status, "status-info")
        label = STATUS_LABELS.get(status, status.upper())
        name = r.get("name", r.get("source", "未知"))
        message = r.get("message", "")
        rows += f"""
        <tr>
            <td>{idx}</td>
            <td>{name}</td>
            <td><span class="status-badge {css_cls}">{label}</span></td>
            <td>{message}</td>
        </tr>"""
    return f"""
<h2 style="margin-bottom:16px;">详细检测结果</h2>
<table>
    <thead><tr><th>#</th><th>检测项目</th><th>状态</th><th>说明</th></tr></thead>
    <tbody>{rows}</tbody>
</table>"""


def _garbage_list(garbage_items: List[Dict[str, Any]]) -> str:
    if not garbage_items:
        return ""
    items = ""
    for g in garbage_items[:20]:
        name = g.get("name", g.get("path", "未知"))
        size_str = g.get("size_str", "未知")
        items += f'<div class="junk-item"><span>{name}</span><span class="size">{size_str}</span></div>'
    total = len(garbage_items)
    more = f'<p style="color:#8b949e;">... 以及其他 {total - 20} 项</p>' if total > 20 else ""
    return f"""
<div class="garbage-section">
<h2>垃圾文件清单 ({total} 项)</h2>
<div class="junk-list">{items}</div>{more}
</div>"""


def _suggestions_html(suggestions: List[str]) -> str:
    if not suggestions:
        return ""
    lis = "\n".join(f"<li>{s}</li>" for s in suggestions)
    return f"""
<h2 style="margin-bottom:16px;color:#f0883e;">优化建议</h2>
<ol style="margin-left:20px;color:#c9d1d9;">{lis}</ol>"""


def main(results: List[Dict[str, Any]],
         output_path: str = None,
         garbage_items: List[Dict[str, Any]] = None,
         suggestions: List[str] = None) -> str:
    """
    生成 HTML 健康报告。

    Args:
        results: 诊断结果列表 [{name, status, message}, ...]
        output_path: 输出 .html 文件路径，默认为 ~/PCHealthReports/report_<timestamp>.html
        garbage_items: 垃圾文件清单 [{path, size_str}, ...]
        suggestions: 优化建议列表

    Returns:
        str: 生成的 HTML 文件路径
    """
    if garbage_items is None:
        garbage_items = []
    if suggestions is None:
        suggestions = []

    # 确定输出路径
    if output_path is None:
        from pchealth.config import get_report_dir
        report_dir = get_report_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = str(report_dir / f"report_{timestamp}.html")

    score = _calculate_score(results)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>PCHealthAgent — 电脑健康报告</title>
    <style>{_CSS}</style>
</head>
<body>
    <div class="header">
        <h1>PCHealthAgent 电脑健康报告</h1>
        <p class="subtitle">生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | {'Windows' if is_windows() else 'Linux' if is_linux() else '未知'} 平台</p>
    </div>

    {_summary_cards(score, results)}

    <h2 style="margin-bottom:16px;">趋势图表</h2>
    <div class="chart-placeholder">
        <div class="icon">📈</div>
        <p>趋势图表功能将在后续版本中提供。这里将显示历史 CPU / 内存 / 磁盘使用率趋势。</p>
    </div>

    {_garbage_list(garbage_items)}

    {_detail_table(results)}

    {_suggestions_html(suggestions)}

    <div class="footer">
        <p>PCHealthAgent v1.0.0 — 全方位电脑健康筛查/诊断/修复助手</p>
        <p>本报告由自动化工具生成，仅供参考。</p>
    </div>
</body>
</html>"""

    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html)
    except Exception as e:
        print(f"写入报告失败: {e}")
        return ""

    return output_path
