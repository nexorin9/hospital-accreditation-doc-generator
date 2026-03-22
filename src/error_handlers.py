"""统一错误处理模块 - 等级评审材料自动生成与校验系统"""
import logging
import traceback
from typing import Optional, Callable, Any
from functools import wraps

from src.errors import (
    HospitalAccreditationError,
    DataLoadError,
    LLMAPIError,
    VerificationError,
    ConfigurationError,
    ValidationError,
    ExportError,
    DocumentGenerationError,
    TemplateRenderError,
    RateLimitError,
    AuthenticationError,
    NetworkError,
)

logger = logging.getLogger(__name__)


class ErrorHandler:
    """错误处理器"""

    def __init__(self, logger_instance: Optional[logging.Logger] = None):
        self.logger = logger_instance or logger
        self.error_counts = {}

    def handle_exception(
        self,
        exc: Exception,
        context: Optional[str] = None,
        reraise: bool = False,
    ) -> Optional[str]:
        """
        处理异常并返回错误消息

        Args:
            exc: 异常对象
            context: 上下文信息
            reraise: 是否重新抛出

        Returns:
            错误消息字符串
        """
        error_type = type(exc).__name__
        self.error_counts[error_type] = self.error_counts.get(error_type, 0) + 1

        if context:
            self.logger.error(f"[{context}] {exc}", exc_info=True)
        else:
            self.logger.error(str(exc), exc_info=True)

        if reraise:
            raise

        return str(exc)

    def get_error_summary(self) -> dict:
        """获取错误统计摘要"""
        return {
            "total_errors": sum(self.error_counts.values()),
            "error_types": dict(self.error_counts),
        }

    def reset_counts(self):
        """重置错误计数"""
        self.error_counts.clear()


# 全局错误处理器实例
_global_handler = ErrorHandler()


def get_error_handler() -> ErrorHandler:
    """获取全局错误处理器"""
    return _global_handler


def handle_errors(context: str = "", reraise: bool = False) -> Callable:
    """
    装饰器：自动捕获并处理异常

    Usage:
        @handle_errors("数据加载")
        def load_data():
            ...
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            try:
                return func(*args, **kwargs)
            except HospitalAccreditionError:
                # 自定义异常，直接记录并按需重新抛出
                _global_handler.handle_exception(
                    args[0] if args else None,
                    context=context,
                    reraise=reraise,
                )
                if reraise:
                    raise
            except Exception as e:
                _global_handler.handle_exception(e, context=context, reraise=reraise)
                if reraise:
                    raise

        return wrapper

    return decorator


def register_cli_error_handler():
    """注册 CLI 全局错误处理"""

    def cli_exception_handler(exc_type, exc_value, exc_tb):
        """CLI 全局异常处理器"""
        if issubclass(exc_type, KeyboardInterrupt):
            # 用户中断，不打印堆栈
            return None

        error_msg = "".join(
            traceback.format_exception(exc_type, exc_value, exc_tb)
        )

        if issubclass(exc_type, DataLoadError):
            logger.error(f"数据加载错误: {exc_value}")
        elif issubclass(exc_type, LLMAPIError):
            logger.error(f"LLM API 调用错误: {exc_value}")
        elif issubclass(exc_type, VerificationError):
            logger.error(f"文档校验错误: {exc_value}")
        elif issubclass(exc_type, ConfigurationError):
            logger.error(f"配置错误: {exc_value}")
        elif issubclass(exc_type, ValidationError):
            logger.error(f"数据验证错误: {exc_value}")
        elif issubclass(exc_type, ExportError):
            logger.error(f"导出错误: {exc_value}")
        elif issubclass(exc_type, DocumentGenerationError):
            logger.error(f"文档生成错误: {exc_value}")
        elif issubclass(exc_type, HospitalAccreditionError):
            logger.error(f"系统错误: {exc_value}")
        else:
            logger.error(f"未预期的错误:\n{error_msg}")

        return 1  # 退出码

    # 注册 hook（仅在导入时生效，实际使用需要在 main 中显式调用）
    return cli_exception_handler


def format_flask_error(error: Exception) -> dict:
    """
    格式化 Flask 错误为统一 JSON 响应

    Args:
        error: 异常对象

    Returns:
        错误响应字典
    """
    if isinstance(error, HospitalAccreditionError):
        return {
            "success": False,
            "error": error.__class__.__name__,
            "message": error.message,
            "code": error.code,
            "details": error.details,
        }
    else:
        return {
            "success": False,
            "error": type(error).__name__,
            "message": str(error),
            "code": "INTERNAL_ERROR",
            "details": {},
        }


def register_flask_errorhandlers(app):
    """
    为 Flask 应用注册全局错误处理器

    Args:
        app: Flask 应用实例
    """
    from flask import jsonify

    @app.errorhandler(HospitalAccreditionError)
    def handle_hospital_error(error):
        """处理自定义医院评审异常"""
        logger.warning(f"业务异常: {error}")
        return jsonify(format_flask_error(error)), 400

    @app.errorhandler(DataLoadError)
    def handle_data_load_error(error):
        """处理数据加载异常"""
        logger.error(f"数据加载失败: {error}")
        return jsonify(format_flask_error(error)), 400

    @app.errorhandler(LLMAPIError)
    def handle_llm_api_error(error):
        """处理 LLM API 异常"""
        logger.error(f"LLM API 调用失败: {error}")
        status_code = 401 if isinstance(error, AuthenticationError) else 503
        return jsonify(format_flask_error(error)), status_code

    @app.errorhandler(RateLimitError)
    def handle_rate_limit_error(error):
        """处理限流异常"""
        logger.warning(f"API 限流: {error}")
        response = jsonify(format_flask_error(error))
        response.headers["Retry-After"] = str(error.retry_after or 60)
        return response, 429

    @app.errorhandler(ValidationError)
    def handle_validation_error(error):
        """处理验证异常"""
        logger.warning(f"数据验证失败: {error}")
        return jsonify(format_flask_error(error)), 400

    @app.errorhandler(404)
    def handle_not_found(error):
        """处理 404 错误"""
        return jsonify({
            "success": False,
            "error": "NotFoundError",
            "message": "请求的资源不存在",
            "code": "NOT_FOUND",
        }), 404

    @app.errorhandler(413)
    def handle_request_entity_too_large(error):
        """处理文件过大错误"""
        return jsonify({
            "success": False,
            "error": "FileTooLargeError",
            "message": "上传的文件过大（最大 16MB）",
            "code": "FILE_TOO_LARGE",
        }), 413

    @app.errorhandler(500)
    def handle_internal_error(error):
        """处理 500 错误"""
        logger.error(f"服务器内部错误: {error}", exc_info=True)
        return jsonify({
            "success": False,
            "error": "InternalServerError",
            "message": "服务器内部错误，请稍后重试",
            "code": "INTERNAL_ERROR",
        }), 500

    @app.errorhandler(Exception)
    def handle_generic_exception(error):
        """处理所有未捕获的异常"""
        logger.error(f"未捕获的异常: {error}", exc_info=True)
        return jsonify({
            "success": False,
            "error": type(error).__name__,
            "message": str(error),
            "code": "UNHANDLED_ERROR",
        }), 500
