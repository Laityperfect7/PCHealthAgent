"""
扫描模块 - 垃圾文件检测
提供 junk_scanner 兼容接口供 CLI 调用
"""

from typing import Any, Dict, List, Optional


class JunkScanner:
    """垃圾扫描器统一入口 — 兼容 CLI 的 junk_scanner.main() 调用风格"""

    @staticmethod
    def main(categories: Optional[List[str]] = None, min_age_days: int = 7) -> Dict[str, Any]:
        """运行所有垃圾扫描器，返回汇总结果"""
        import importlib

        scanner_modules = [
            ("temp_files", "scan_temp_files", "临时文件"),
            ("cache_files", "scan_cache_files", "缓存文件"),
            ("log_files", "scan_log_files", "日志文件"),
            ("download_junk", "scan_download_junk", "下载目录"),
            ("recycle_bin", "scan_recycle_bin", "回收站"),
            ("old_updates", "scan_old_updates", "旧更新缓存"),
            ("broken_links", "scan_broken_links", "失效快捷方式"),
        ]

        all_results = []
        total_count = 0
        total_size = 0

        for module_name, func_name, display_name in scanner_modules:
            try:
                mod = importlib.import_module(f"pchealth.scanner.{module_name}")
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

    @staticmethod
    def clean(dry_run: bool = False, auto_safe: bool = False) -> Dict[str, Any]:
        """清理垃圾文件"""
        import os
        result = JunkScanner.main()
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

        return {
            "cleaned_count": cleaned_count,
            "freed_bytes": freed_bytes,
            "freed_mb": round(freed_bytes / (1024 * 1024), 2),
            "dry_run": dry_run,
        }


# 导出供 CLI 的 "from pchealth.scanner import junk_scanner" 使用
junk_scanner = JunkScanner()
