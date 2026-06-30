"""
配置管理：加载、合并默认配置和用户配置
"""

import json
import os
from pathlib import Path
from typing import Any, Dict


def _get_config_dir() -> Path:
    """获取配置目录路径"""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.join(os.path.expanduser("~"), ".config"))
    return Path(base) / "PCHealthAgent"


def _get_project_root() -> Path:
    """获取项目根目录（用于读取默认配置）"""
    return Path(__file__).parent.parent


def _ensure_config_dir() -> Path:
    """确保配置目录存在，不存在则创建并复制默认配置"""
    config_dir = _get_config_dir()
    config_dir.mkdir(parents=True, exist_ok=True)

    config_file = config_dir / "settings.json"
    if not config_file.exists():
        default_config = _get_project_root() / "config" / "default.json"
        if default_config.exists():
            import shutil
            shutil.copy(str(default_config), str(config_file))

    return config_dir


# 模块级缓存
_config_cache: Dict[str, Any] = {}


def load_config(force_reload: bool = False) -> Dict[str, Any]:
    """加载配置（带缓存），合并默认值和用户设置"""
    global _config_cache
    if _config_cache and not force_reload:
        return _config_cache

    # 读取默认配置
    default_path = _get_project_root() / "config" / "default.json"
    config = {}
    if default_path.exists():
        with open(default_path, "r", encoding="utf-8") as f:
            config = json.load(f)

    # 合并用户配置
    user_path = _get_config_dir() / "settings.json"
    if user_path.exists():
        with open(user_path, "r", encoding="utf-8") as f:
            user_config = json.load(f)
            _deep_merge(config, user_config)

    _config_cache = config
    return config


def get_config(key: str = None, default: Any = None) -> Any:
    """获取配置值，支持点号分隔的嵌套 key，如 'thresholds.cpu_temp_c_warn'"""
    config = load_config()
    if key is None:
        return config

    parts = key.split(".")
    value = config
    for part in parts:
        if isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return default
    return value


def save_config(config: Dict[str, Any]) -> None:
    """保存用户配置"""
    _ensure_config_dir()
    user_path = _get_config_dir() / "settings.json"
    with open(user_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=4, ensure_ascii=False)
    global _config_cache
    _config_cache = config


def _deep_merge(base: Dict, override: Dict) -> None:
    """递归合并 override 到 base（原地修改）"""
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value


def get_data_dir() -> Path:
    """获取数据存储目录"""
    config_dir = _ensure_config_dir()
    data_dir = config_dir / "history"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_report_dir() -> Path:
    """获取报告输出目录"""
    custom = get_config("paths.report_dir")
    if custom:
        return Path(custom)
    report_dir = Path.home() / "PCHealthReports"
    report_dir.mkdir(parents=True, exist_ok=True)
    return report_dir
