"""审计日志模块测试"""
import os
import csv
import json
import time
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

# 确保导入路径正确
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.audit import (
    AuditLog,
    AuditLogger,
    audit_log,
    query_audit_logs,
    export_audit_logs_to_csv,
    get_audit_statistics,
    get_audit_logger,
)


class TestAuditLog:
    """测试 AuditLog 数据类"""

    def test_audit_log_creation(self):
        """测试审计日志创建"""
        log = AuditLog(
            timestamp=datetime.now().isoformat(),
            operation_type="generate_document",
            user="test_user",
            input_summary="indicators: 10",
            output_summary="document length: 500",
            duration_ms=1500.5,
            status="success",
        )
        assert log.operation_type == "generate_document"
        assert log.user == "test_user"
        assert log.duration_ms == 1500.5
        assert log.status == "success"

    def test_audit_log_to_dict(self):
        """测试转换为字典"""
        log = AuditLog(
            timestamp="2024-01-01T10:00:00",
            operation_type="verify_document",
            user="admin",
            input_summary="document + indicators",
            output_summary="10 verified, 0 mismatches",
            duration_ms=500.0,
        )
        d = log.to_dict()
        assert d["operation_type"] == "verify_document"
        assert d["user"] == "admin"
        assert d["duration_ms"] == 500.0

    def test_audit_log_from_dict(self):
        """测试从字典创建"""
        data = {
            "timestamp": "2024-01-01T10:00:00",
            "operation_type": "pipeline",
            "user": "operator",
            "input_summary": "full data",
            "output_summary": "document + report",
            "duration_ms": 3000.0,
            "status": "success",
            "error_message": "",
            "session_id": "abc123",
            "ip_address": "127.0.0.1",
            "request_id": "req456",
        }
        log = AuditLog.from_dict(data)
        assert log.operation_type == "pipeline"
        assert log.session_id == "abc123"


class TestAuditLogger:
    """测试 AuditLogger 类"""

    @pytest.fixture
    def temp_log_dir(self):
        """创建临时日志目录"""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    @pytest.fixture
    def audit_logger(self, temp_log_dir):
        """创建使用临时目录的审计日志记录器"""
        return AuditLogger(log_dir=temp_log_dir)

    def test_log_creates_file(self, audit_logger, temp_log_dir):
        """测试记录日志会创建文件"""
        audit_logger.log(
            action="generate_document",
            input_summary="test input",
            output_summary="test output",
            duration=1.5,
        )

        # 检查日志文件是否创建
        files = list(temp_log_dir.glob("audit_*.jsonl"))
        assert len(files) == 1

    def test_log_writes_correct_data(self, audit_logger, temp_log_dir):
        """测试日志写入正确的数据"""
        audit_logger.log(
            action="verify_document",
            input_summary="doc.txt + indicators.csv",
            output_summary="5 consistent, 1 mismatch",
            duration=0.8,
            status="success",
            user="testuser",
        )

        log_file = list(temp_log_dir.glob("audit_*.jsonl"))[0]
        with open(log_file, "r", encoding="utf-8") as f:
            line = f.readline()
            data = json.loads(line)

        assert data["operation_type"] == "verify_document"
        assert data["user"] == "testuser"
        assert data["status"] == "success"
        assert data["duration_ms"] == 800.0  # 0.8秒 = 800毫秒

    def test_log_failure_case(self, audit_logger, temp_log_dir):
        """测试记录失败案例"""
        audit_logger.log(
            action="generate_document",
            input_summary="indicators",
            output_summary="",
            duration=0.1,
            status="failure",
            error_message="API key invalid",
        )

        log_file = list(temp_log_dir.glob("audit_*.jsonl"))[0]
        with open(log_file, "r", encoding="utf-8") as f:
            line = f.readline()
            data = json.loads(line)

        assert data["status"] == "failure"
        assert data["error_message"] == "API key invalid"

    def test_query_by_time_range(self, audit_logger, temp_log_dir):
        """测试按时间范围查询"""
        # 记录两条日志
        audit_logger.log(action="op1", input_summary="a", output_summary="b", duration=1.0)
        time.sleep(0.01)
        audit_logger.log(action="op2", input_summary="c", output_summary="d", duration=2.0)

        # 查询
        logs = audit_logger.query(limit=10)
        assert len(logs) == 2
        assert logs[0].operation_type == "op1"
        assert logs[1].operation_type == "op2"

    def test_query_by_operation_type(self, audit_logger, temp_log_dir):
        """测试按操作类型查询"""
        audit_logger.log(action="generate_document", input_summary="a", output_summary="b", duration=1.0)
        audit_logger.log(action="verify_document", input_summary="c", output_summary="d", duration=2.0)
        audit_logger.log(action="generate_document", input_summary="e", output_summary="f", duration=3.0)

        logs = audit_logger.query(operation_type="generate_document", limit=10)
        assert len(logs) == 2
        assert all(log.operation_type == "generate_document" for log in logs)

    def test_query_by_user(self, audit_logger, temp_log_dir):
        """测试按用户查询"""
        audit_logger.log(action="op", input_summary="a", output_summary="b", duration=1.0, user="alice")
        audit_logger.log(action="op", input_summary="c", output_summary="d", duration=2.0, user="bob")
        audit_logger.log(action="op", input_summary="e", output_summary="f", duration=3.0, user="alice")

        logs = audit_logger.query(user="alice", limit=10)
        assert len(logs) == 2
        assert all(log.user == "alice" for log in logs)

    def test_query_by_status(self, audit_logger, temp_log_dir):
        """测试按状态查询"""
        audit_logger.log(action="op", input_summary="a", output_summary="b", duration=1.0, status="success")
        audit_logger.log(action="op", input_summary="c", output_summary="d", duration=2.0, status="failure")

        logs = audit_logger.query(status="failure", limit=10)
        assert len(logs) == 1
        assert logs[0].status == "failure"

    def test_query_limit(self, audit_logger, temp_log_dir):
        """测试查询条数限制"""
        for i in range(20):
            audit_logger.log(action="op", input_summary=str(i), output_summary="x", duration=1.0)

        logs = audit_logger.query(limit=5)
        assert len(logs) == 5

    def test_export_to_csv(self, audit_logger, temp_log_dir):
        """测试导出为 CSV"""
        audit_logger.log(action="generate_document", input_summary="a", output_summary="b", duration=1.0, user="alice")
        audit_logger.log(action="verify_document", input_summary="c", output_summary="d", duration=2.0, user="bob")

        output_path = temp_log_dir / "audit_export.csv"
        count = audit_logger.export_to_csv(output_path)

        assert count == 2
        assert output_path.exists()

        # 验证 CSV 内容
        with open(output_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert len(rows) == 2
        assert rows[0]["operation_type"] == "generate_document"
        assert rows[1]["operation_type"] == "verify_document"

    def test_export_to_csv_with_filter(self, audit_logger, temp_log_dir):
        """测试带过滤条件的 CSV 导出"""
        audit_logger.log(action="generate_document", input_summary="a", output_summary="b", duration=1.0, user="alice")
        audit_logger.log(action="verify_document", input_summary="c", output_summary="d", duration=2.0, user="bob")

        output_path = temp_log_dir / "audit_export.csv"
        count = audit_logger.export_to_csv(output_path, operation_type="generate_document")

        assert count == 1

        with open(output_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert len(rows) == 1
        assert rows[0]["user"] == "alice"

    def test_get_statistics(self, audit_logger, temp_log_dir):
        """测试统计信息"""
        audit_logger.log(action="generate_document", input_summary="a", output_summary="b", duration=1.0)
        audit_logger.log(action="generate_document", input_summary="c", output_summary="d", duration=2.0)
        audit_logger.log(action="verify_document", input_summary="e", output_summary="f", duration=3.0, status="failure")

        stats = audit_logger.get_statistics()

        assert stats["total_count"] == 3
        assert stats["by_operation_type"]["generate_document"]["count"] == 2
        assert stats["by_operation_type"]["verify_document"]["count"] == 1
        assert stats["by_status"]["success"] == 2
        assert stats["by_status"]["failure"] == 1

    def test_get_statistics_empty(self, audit_logger):
        """测试空日志的统计信息"""
        stats = audit_logger.get_statistics()

        assert stats["total_count"] == 0
        assert stats["by_operation_type"] == {}

    def test_session_id_persists(self, audit_logger):
        """测试会话 ID 在同一记录器实例中保持一致"""
        session1 = audit_logger.session_id
        audit_logger.log(action="op1", input_summary="a", output_summary="b", duration=1.0)
        session2 = audit_logger.session_id
        audit_logger.log(action="op2", input_summary="c", output_summary="d", duration=1.0)

        assert session1 == session2


class TestConvenienceFunctions:
    """测试便捷函数"""

    def test_audit_log_function(self, tmp_path):
        """测试 audit_log 便捷函数"""
        # 临时覆盖日志目录
        import src.audit
        original_logger = src.audit._global_audit_logger
        src.audit._global_audit_logger = AuditLogger(log_dir=tmp_path)

        try:
            log_id = audit_log(
                action="test_action",
                input_summary="input",
                output_summary="output",
                duration=1.0,
            )
            assert log_id != ""

            # 验证已写入
            logs = query_audit_logs()
            assert len(logs) >= 1
        finally:
            src.audit._global_audit_logger = original_logger

    def test_get_audit_logger_singleton(self, tmp_path):
        """测试全局审计日志记录器是单例"""
        import src.audit

        original_logger = src.audit._global_audit_logger
        src.audit._global_audit_logger = None  # 重置

        try:
            logger1 = get_audit_logger()
            logger2 = get_audit_logger()
            assert logger1 is logger2
        finally:
            src.audit._global_audit_logger = original_logger


class TestAuditLogIntegration:
    """集成测试"""

    def test_full_workflow(self, tmp_path):
        """测试完整工作流"""
        logger = AuditLogger(log_dir=tmp_path)

        # 1. 生成文档
        start = time.time()
        logger.log(
            action="generate_document",
            input_summary="indicators: 15, dimensions: medical_quality,nursing",
            output_summary="document length: 2000 chars",
            duration=time.time() - start,
            user="cli_user",
        )

        # 2. 校验文档
        start = time.time()
        logger.log(
            action="verify_document",
            input_summary="document + 15 indicators",
            output_summary="15 consistent, 0 mismatches",
            duration=time.time() - start,
            user="cli_user",
        )

        # 3. 导出 CSV
        output_path = tmp_path / "export.csv"
        count = logger.export_to_csv(output_path)
        assert count == 2

        # 4. 获取统计
        stats = logger.get_statistics()
        assert stats["total_count"] == 2
        assert stats["by_operation_type"]["generate_document"]["count"] == 1
        assert stats["by_operation_type"]["verify_document"]["count"] == 1
