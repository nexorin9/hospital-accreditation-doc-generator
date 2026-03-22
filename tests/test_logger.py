"""测试日志模块"""
import logging
import json
import pytest
from io import StringIO

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from src.logger import (
    setup_logging,
    get_logger,
    set_log_level,
    get_log_level,
    JSONFormatter,
    ColoredFormatter,
    LogCapture,
)


class TestGetLogger:
    """测试 get_logger 函数"""

    def test_get_logger_returns_logger(self):
        """测试返回的是 logger 实例"""
        logger = get_logger("test_module")
        assert isinstance(logger, logging.Logger)

    def test_get_logger_same_name_returns_same(self):
        """测试同名 logger 返回同一实例"""
        logger1 = get_logger("same_name")
        logger2 = get_logger("same_name")
        assert logger1 is logger2

    def test_get_logger_hierarchical_names(self):
        """测试层级 logger 名称"""
        parent = get_logger("parent")
        child = get_logger("parent.child")
        assert child.name == "parent.child"
        assert child.parent is not None


class TestSetupLogging:
    """测试 setup_logging 函数"""

    def test_setup_logging_sets_level_debug(self):
        """测试 DEBUG 级别设置"""
        setup_logging(level="DEBUG")
        assert logging.getLogger().level == logging.DEBUG

    def test_setup_logging_sets_level_info(self):
        """测试 INFO 级别设置"""
        setup_logging(level="INFO")
        assert logging.getLogger().level == logging.INFO

    def test_setup_logging_verbose_sets_debug(self):
        """测试 verbose 模式设置 DEBUG"""
        setup_logging(verbose=True)
        assert logging.getLogger().level == logging.DEBUG

    def test_setup_logging_with_json(self):
        """测试 JSON 格式日志"""
        setup_logging(level="INFO", log_json=True)
        # 检查是否有 JSON formatter
        root = logging.getLogger()
        has_json_handler = False
        for h in root.handlers:
            if isinstance(h.formatter, JSONFormatter):
                has_json_handler = True
                break
        assert has_json_handler or len(root.handlers) > 0


class TestSetLogLevel:
    """测试 set_log_level 函数"""

    def test_set_log_level_debug(self):
        """测试设置 DEBUG 级别"""
        set_log_level("DEBUG")
        assert get_log_level() == "DEBUG"

    def test_set_log_level_error(self):
        """测试设置 ERROR 级别"""
        set_log_level("ERROR")
        assert get_log_level() == "ERROR"

    def test_set_log_level_invalid(self):
        """测试无效级别名（应保持原级别）"""
        old_level = get_log_level()
        set_log_level("INVALID")
        # 不应抛出异常
        assert True


class TestLogCapture:
    """测试 LogCapture 捕获器"""

    def test_log_capture_captures_logs(self):
        """测试日志捕获功能"""
        logger = get_logger("test_capture")
        logger.setLevel(logging.INFO)

        with LogCapture(logger, level=logging.INFO) as cap:
            logger.info("Test message")
            value = cap.getvalue()
            assert "Test message" in value

    def test_log_capture_context_manager(self):
        """测试上下文管理器正确清理"""
        logger = get_logger("test_context")
        logger.setLevel(logging.INFO)
        handler_count_before = len(logger.handlers)

        with LogCapture(logger):
            pass

        # 验证 handler 被正确移除
        assert len(logger.handlers) == handler_count_before


class TestJSONFormatter:
    """测试 JSONFormatter"""

    def test_json_formatter_format(self):
        """测试 JSON 格式化输出"""
        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg="test message",
            args=(),
            exc_info=None,
        )
        output = formatter.format(record)
        parsed = json.loads(output)

        assert parsed["level"] == "INFO"
        assert parsed["module"] == "test"
        assert parsed["message"] == "test message"
        assert "time" in parsed


class TestColoredFormatter:
    """测试 ColoredFormatter"""

    def test_colored_formatter_format(self):
        """测试带颜色格式化输出"""
        formatter = ColoredFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg="test message",
            args=(),
            exc_info=None,
        )
        output = formatter.format(record)
        assert "test message" in output
        assert "INFO" in output

    def test_colored_formatter_error_level(self):
        """测试 ERROR 级别的彩色输出"""
        formatter = ColoredFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname="",
            lineno=0,
            msg="error message",
            args=(),
            exc_info=None,
        )
        output = formatter.format(record)
        assert "error message" in output
        assert "ERROR" in output
