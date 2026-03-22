"""审计日志模块 - 用于合规追踪"""
import os
import csv
import json
import logging
import getpass
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from threading import Lock
import uuid

logger = logging.getLogger(__name__)

# 全局锁，保证线程安全
_audit_lock = Lock()

# 审计日志目录
def get_audit_log_dir() -> Path:
    """获取审计日志目录，默认 ~/.hospital_accreditation/audit_logs/"""
    home_dir = Path.home()
    audit_dir = home_dir / ".hospital_accreditation" / "audit_logs"
    audit_dir.mkdir(parents=True, exist_ok=True)
    return audit_dir


# 操作类型枚举
OPERATION_TYPES = [
    "generate_document",   # 生成文档
    "verify_document",     # 校验文档
    "pipeline",            # 完整流程
    "config_save",         # 配置保存
    "config_load",         # 配置加载
    "config_reset",        # 配置重置
    "upload_file",         # 文件上传
    "export_report",       # 导出报告
    "api_request",        # API 请求
    "task_submit",        # 任务提交
    "task_cancel",        # 任务取消
]


@dataclass
class AuditLog:
    """审计日志数据类"""
    timestamp: str                    # 时间戳 (ISO 格式)
    operation_type: str               # 操作类型
    user: str                         # 操作用户
    input_summary: str                # 输入摘要
    output_summary: str               # 输出摘要
    duration_ms: float               # 耗时（毫秒）
    status: str = "success"          # 状态: success/failure
    error_message: str = ""          # 错误信息（如果失败）
    session_id: str = ""             # 会话 ID
    ip_address: str = ""            # IP 地址（Web/API 用）
    request_id: str = ""             # 请求 ID

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AuditLog":
        """从字典创建"""
        return cls(**data)


class AuditLogger:
    """审计日志记录器"""

    def __init__(self, log_dir: Optional[Path] = None):
        self.log_dir = log_dir or get_audit_log_dir()
        self._current_session_id = str(uuid.uuid4())[:8]

    @property
    def session_id(self) -> str:
        """获取当前会话 ID"""
        return self._current_session_id

    def _get_log_file_path(self, date: Optional[datetime] = None) -> Path:
        """获取指定日期的日志文件路径"""
        if date is None:
            date = datetime.now()
        filename = f"audit_{date.strftime('%Y%m%d')}.jsonl"
        return self.log_dir / filename

    def log(
        self,
        action: str,
        input_summary: str,
        output_summary: str,
        duration: float,
        status: str = "success",
        error_message: str = "",
        user: Optional[str] = None,
        ip_address: str = "",
        request_id: str = "",
    ) -> str:
        """
        记录审计日志

        Args:
            action: 操作类型
            input_summary: 输入摘要
            output_summary: 输出摘要
            duration: 耗时（秒）
            status: 状态 (success/failure)
            error_message: 错误信息
            user: 操作用户
            ip_address: IP 地址
            request_id: 请求 ID

        Returns:
            审计日志 ID
        """
        audit_id = str(uuid.uuid4())[:12]

        if user is None:
            user = getpass.getuser()

        audit_log = AuditLog(
            timestamp=datetime.now().isoformat(),
            operation_type=action,
            user=user,
            input_summary=input_summary,
            output_summary=output_summary,
            duration_ms=duration * 1000,  # 转换为毫秒
            status=status,
            error_message=error_message,
            session_id=self._current_session_id,
            ip_address=ip_address,
            request_id=request_id or audit_id,
        )

        # 写入日志文件
        with _audit_lock:
            log_file = self._get_log_file_path()
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(audit_log.to_dict(), ensure_ascii=False) + "\n")

        logger.debug(f"审计日志已记录: {action} by {user}, duration={duration:.2f}s")
        return audit_id

    def query(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        operation_type: Optional[str] = None,
        user: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 100,
    ) -> List[AuditLog]:
        """
        查询审计日志

        Args:
            start_time: 开始时间
            end_time: 结束时间
            operation_type: 操作类型
            user: 操作用户
            status: 状态
            limit: 返回条数限制

        Returns:
            审计日志列表
        """
        results: List[AuditLog] = []

        # 确定查询的日期范围
        if start_time is None:
            start_time = datetime.now() - timedelta(days=7)
        if end_time is None:
            end_time = datetime.now()

        current_date = start_time
        while current_date <= end_time:
            log_file = self._get_log_file_path(current_date)
            if log_file.exists():
                with open(log_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                            audit_log = AuditLog.from_dict(data)

                            # 应用过滤条件
                            log_time = datetime.fromisoformat(audit_log.timestamp)
                            if log_time < start_time or log_time > end_time:
                                continue
                            if operation_type and audit_log.operation_type != operation_type:
                                continue
                            if user and audit_log.user != user:
                                continue
                            if status and audit_log.status != status:
                                continue

                            results.append(audit_log)

                            if len(results) >= limit:
                                return results
                        except (json.JSONDecodeError, KeyError):
                            continue

            current_date += timedelta(days=1)

        return results

    def export_to_csv(
        self,
        output_path: Path,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        operation_type: Optional[str] = None,
        user: Optional[str] = None,
    ) -> int:
        """
        导出审计日志到 CSV 文件

        Args:
            output_path: 输出文件路径
            start_time: 开始时间
            end_time: 结束时间
            operation_type: 操作类型
            user: 操作用户

        Returns:
            导出的记录数
        """
        logs = self.query(
            start_time=start_time,
            end_time=end_time,
            operation_type=operation_type,
            user=user,
            limit=100000,  # 大量导出
        )

        if not logs:
            return 0

        # 确保目录存在
        output_path.parent.mkdir(parents=True, exist_ok=True)

        fieldnames = [
            "timestamp", "operation_type", "user", "input_summary",
            "output_summary", "duration_ms", "status", "error_message",
            "session_id", "ip_address", "request_id",
        ]

        with open(output_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for log in logs:
                writer.writerow(log.to_dict())

        return len(logs)

    def get_statistics(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """
        获取审计日志统计信息

        Args:
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            统计信息字典
        """
        logs = self.query(start_time=start_time, end_time=end_time, limit=100000)

        if not logs:
            return {
                "total_count": 0,
                "by_operation_type": {},
                "by_status": {},
                "by_user": {},
                "avg_duration_ms": 0,
            }

        # 按操作类型统计
        by_operation = {}
        for log in logs:
            op = log.operation_type
            if op not in by_operation:
                by_operation[op] = {"count": 0, "success": 0, "failure": 0, "total_duration": 0}
            by_operation[op]["count"] += 1
            by_operation[op]["total_duration"] += log.duration_ms
            if log.status == "success":
                by_operation[op]["success"] += 1
            else:
                by_operation[op]["failure"] += 1

        # 按状态统计
        by_status = {}
        for log in logs:
            status = log.status
            by_status[status] = by_status.get(status, 0) + 1

        # 按用户统计
        by_user = {}
        for log in logs:
            u = log.user
            by_user[u] = by_user.get(u, 0) + 1

        # 计算平均耗时
        total_duration = sum(log.duration_ms for log in logs)
        avg_duration = total_duration / len(logs) if logs else 0

        # 计算平均耗时（按操作类型）
        for op in by_operation:
            count = by_operation[op]["count"]
            by_operation[op]["avg_duration_ms"] = by_operation[op]["total_duration"] / count if count > 0 else 0
            del by_operation[op]["total_duration"]  # 删除中间数据

        return {
            "total_count": len(logs),
            "by_operation_type": by_operation,
            "by_status": by_status,
            "by_user": by_user,
            "avg_duration_ms": avg_duration,
            "start_time": start_time.isoformat() if start_time else None,
            "end_time": end_time.isoformat() if end_time else None,
        }


# 全局审计日志记录器实例
_global_audit_logger: Optional[AuditLogger] = None


def get_audit_logger() -> AuditLogger:
    """获取全局审计日志记录器（单例）"""
    global _global_audit_logger
    if _global_audit_logger is None:
        _global_audit_logger = AuditLogger()
    return _global_audit_logger


def audit_log(
    action: str,
    input_summary: str,
    output_summary: str,
    duration: float,
    status: str = "success",
    error_message: str = "",
    user: Optional[str] = None,
    ip_address: str = "",
    request_id: str = "",
) -> str:
    """
    便捷函数：记录审计日志

    Args:
        action: 操作类型
        input_summary: 输入摘要
        output_summary: 输出摘要
        duration: 耗时（秒）
        status: 状态
        error_message: 错误信息
        user: 操作用户
        ip_address: IP 地址
        request_id: 请求 ID

    Returns:
        审计日志 ID
    """
    return get_audit_logger().log(
        action=action,
        input_summary=input_summary,
        output_summary=output_summary,
        duration=duration,
        status=status,
        error_message=error_message,
        user=user,
        ip_address=ip_address,
        request_id=request_id,
    )


def query_audit_logs(
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    operation_type: Optional[str] = None,
    user: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 100,
) -> List[AuditLog]:
    """便捷函数：查询审计日志"""
    return get_audit_logger().query(
        start_time=start_time,
        end_time=end_time,
        operation_type=operation_type,
        user=user,
        status=status,
        limit=limit,
    )


def export_audit_logs_to_csv(
    output_path: Path,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    operation_type: Optional[str] = None,
    user: Optional[str] = None,
) -> int:
    """便捷函数：导出审计日志到 CSV"""
    return get_audit_logger().export_to_csv(
        output_path=output_path,
        start_time=start_time,
        end_time=end_time,
        operation_type=operation_type,
        user=user,
    )


def get_audit_statistics(
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
) -> Dict[str, Any]:
    """便捷函数：获取审计日志统计信息"""
    return get_audit_logger().get_statistics(
        start_time=start_time,
        end_time=end_time,
    )
