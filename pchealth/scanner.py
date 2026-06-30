"""
垃圾扫描统一入口 — 聚合所有扫描模块。
提供 main() 和 clean() 供 CLI 调用。
"""

from typing import Any, Dict, List, Optional


def _run_all_scanners(min_age_days: int = 7) -> Dict[str, Any]:
    """运行所有垃圾扫描器，汇总结果"""
    scanners = [
        ("temp_files", "临时文件"),
        ("cache_files", "缓存文件"),
        ("log_files", "日志文件"),
        ("download_junk", "下载目录"),
        ("recycle_bin", "回收站"),
        ("old_updates", "旧更新缓存"),
        ("broken_links", "失效快捷方式"),
    ]
    all_results = []
    total_count = 0
    total_size = 0

    for module_name, display_name in scanners:
        try:
            import importlib
            mod = importlib.import_module(f"pchealth.scanner.{module_name}")
            # Each module has a scan_xxx function
            func_name = f"scan_{module_name}" if module_name != "download_junk" else "scan_download_junk"
            if module_name == "recycle_bin":
                func_name = "scan_recycle_bin"
            elif module_name == "old_updates":
                func_name = "scan_old_updates"
            elif module_name == "broken_links":
                func_name = "scan_broken_links"

            func = getattr(mod, func_name, None)
            if func is None:
                continue

            r = func()
            r["display_name"] = display_name
            all_results.append(r)
            total_count += r.get("total_count", 0)
            total_size += r.get("total_size_bytes", 0)
        except Exception:
            continue

    return {
        "categories": all_results,
        "total_count": total_count,
        "total_size_bytes": total_size,
        "total_size_mb": round(total_size / (1024 * 1024), 2) if total_size > 0 else 0,
    }


def main(categories: Optional[List[str]] = None, min_age_days: int = 7) -> Dict[str, Any]:
    """垃圾扫描主入口 — 返回汇总结果"""
    return _run_all_scanners(min_age_days=min_age_days)


def clean(dry_run: bool = False, auto_safe: bool = False) -> Dict[str, Any]:
    """清理垃圾文件"""
    import os
    from pathlib import Path

    result = _run_all_scanners()
    cleaned_count = 0
    freed_bytes = 0

    for category in result.get("categories", []):
        for f in category.get("files", []):
            if f.get("safe_to_delete") and auto_safe:
                try:
                    if not dry_run:
                        os.remove(f["path"])
                    cleaned_count += 1
                    freed_bytes += f.get("size_bytes", 0)
                except OSError:
                    pass
            elif not f.get("safe_to_delete") and not dry_run:
                # 需要用户确认的跳过（在 CLI 层面处理）
                pass

    return {
        "cleaned_count": cleaned_count,
        "freed_bytes": freed_bytes,
        "freed_mb": round(freed_bytes / (1024 * 1024), 2),
        "dry_run": dry_run,
    }
