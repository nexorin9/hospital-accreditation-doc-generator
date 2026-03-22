"""统一日志模块 - 等级评审材料自动生成与校验系统"""
import logging
import json
import sys
import io
from datetime import datetime
from pathlib import Path
from typing import Optional


# 全局日志级别
_log_level = logging.INFO
_log_json = False


class JSONFormatter(logging.Formatter):
    """JSON 格式日志格式化器"""

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "time": datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S"),
            "level": record.levelname,
            "module": record.name,
            "message": record.getMessage(),
        }
        # 添加额外字段
        if hasattr(record, "extra"):
            log_data.update(record.extra)

        # 添加异常信息
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data, ensure_ascii=False)


class ColoredFormatter(logging.Formatter):
    """带颜色的控制台格式化器"""

    COLORS = {
        "DEBUG": "\033[36m",    # 青色
        "INFO": "\033[32m",     # 绿色
        "WARNING": "\033[33m",   # 黄色
        "ERROR": "\033[31m",    # 红色
        "CRITICAL": "\033[35m", # 紫色
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, self.RESET)
        level_name = f"{color}{record.levelname}{self.RESET}"
        asctime = getattr(record, "asctime", "")
        name = getattr(record, "name", "")
        message = record.getMessage()
        return f"[{asctime}] [{level_name}] [{name}] {message}"


def setup_logging(
    level: str = "INFO",
    log_json: bool = False,
    log_file: Optional[str] = None,
    verbose: bool = False,
) -> None:
    """
    配置全局日志系统

    Args:
        level: 日志级别 (DEBUG/INFO/WARNING/ERROR/CRITICAL)
        log_json: 是否输出 JSON 格式
        log_file: 日志文件路径（可选）
        verbose: 详细模式，等同于 DEBUG 级别
    """
    global _log_level, _log_json
    _log_level = logging.DEBUG if verbose else getattr(logging, level.upper(), logging.INFO)
    _log_json = log_json

    # 清除现有 handlers
    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # 设置根日志级别
    root_logger.setLevel(_log_level)

    # 控制台 handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(_log_level)

    if log_json:
        console_formatter = JSONFormatter()
    else:
        console_formatter = ColoredFormatter(
            fmt="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    # 文件 handler（可选）
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(_log_level)

        if log_json:
            file_formatter = JSONFormatter()
        else:
            file_formatter = logging.Formatter(
                fmt="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """
    获取指定名称的 logger

    Args:
        name: logger 名称，通常使用模块名如 __name__

    Returns:
        配置好的 logger 实例
    """
    return logging.getLogger(name)


def set_log_level(level: str) -> None:
    """
    动态设置日志级别

    Args:
        level: DEBUG/INFO/WARNING/ERROR/CRITICAL
    """
    global _log_level
    _log_level = getattr(logging, level.upper(), logging.INFO)
    logging.getLogger().setLevel(_log_level)


def get_log_level() -> str:
    """获取当前日志级别名称"""
    return logging.getLevelName(_log_level)


class LogCapture(io.StringIO):
    """日志捕获器，用于测试"""

    def __init__(self, logger: logging.Logger, level: int = logging.INFO):
        super().__init__()
        self.logger = logger
        self.level = level
        self.handler = logging.StreamHandler(self)
        self.handler.setLevel(level)
        self.handler.setFormatter(
            logging.Formatter("[%(levelname)s] %(message)s")
        )

    def __enter__(self):
        self.logger.addHandler(self.handler)
        return self

    def __exit__(self, *args):
        self.logger.removeHandler(self.handler)
        self.handler.close()

    def getvalue(self) -> str:
        return super().getvalue()
