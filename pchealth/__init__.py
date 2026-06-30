"""
PCHealthAgent - 全方位电脑健康筛查/诊断/修复助手
跨平台支持: Windows 10/11, Linux
"""

__version__ = "1.0.0"
__author__ = "PCHealth Contributors"
__license__ = "MIT"

from pchealth.config import load_config, get_config
from pchealth.constants import (
    BUGCHECK_TABLE,
    JUNK_CATEGORIES,
    SEVERITY,
    get_bugcheck_info,
    get_platform_name,
    is_windows,
    is_linux,
)
