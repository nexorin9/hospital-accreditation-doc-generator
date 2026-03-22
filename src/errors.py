"""自定义异常类 - 等级评审材料自动生成与校验系统"""
from typing import Optional, Any, Dict


class HospitalAccreditationError(Exception):
    """基础异常类"""

    def __init__(
        self,
        message: str,
        code: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.message = message
        self.code = code or "UNKNOWN_ERROR"
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "error": self.__class__.__name__,
            "message": self.message,
            "code": self.code,
            "details": self.details,
        }

    def __str__(self) -> str:
        return self.message


class DataLoadError(HospitalAccreditationError):
    """数据加载异常"""

    def __init__(
        self,
        message: str,
        file_path: Optional[str] = None,
        file_format: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        details = details or {}
        if file_path:
            details["file_path"] = file_path
        if file_format:
            details["file_format"] = file_format
        super().__init__(
            message=message,
            code="DATA_LOAD_ERROR",
            details=details,
        )
        self.file_path = file_path
        self.file_format = file_format


class LLMAPIError(HospitalAccreditationError):
    """LLM API 调用异常"""

    def __init__(
        self,
        message: str,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        status_code: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        details = details or {}
        if provider:
            details["provider"] = provider
        if model:
            details["model"] = model
        if status_code is not None:
            details["status_code"] = status_code
        super().__init__(
            message=message,
            code="LLM_API_ERROR",
            details=details,
        )
        self.provider = provider
        self.model = model
        self.status_code = status_code


class VerificationError(HospitalAccreditationError):
    """文档校验异常"""

    def __init__(
        self,
        message: str,
        document_path: Optional[str] = None,
        indicator_count: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        details = details or {}
        if document_path:
            details["document_path"] = document_path
        if indicator_count is not None:
            details["indicator_count"] = indicator_count
        super().__init__(
            message=message,
            code="VERIFICATION_ERROR",
            details=details,
        )
        self.document_path = document_path
        self.indicator_count = indicator_count


class ConfigurationError(HospitalAccreditationError):
    """配置异常"""

    def __init__(
        self,
        message: str,
        config_key: Optional[str] = None,
        config_value: Optional[Any] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        details = details or {}
        if config_key:
            details["config_key"] = config_key
        if config_value is not None:
            details["config_value"] = str(config_value)
        super().__init__(
            message=message,
            code="CONFIG_ERROR",
            details=details,
        )
        self.config_key = config_key
        self.config_value = config_value


class ValidationError(HospitalAccreditationError):
    """数据验证异常"""

    def __init__(
        self,
        message: str,
        field: Optional[str] = None,
        invalid_value: Optional[Any] = None,
        expected_type: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        details = details or {}
        if field:
            details["field"] = field
        if invalid_value is not None:
            details["invalid_value"] = str(invalid_value)
        if expected_type:
            details["expected_type"] = expected_type
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            details=details,
        )
        self.field = field
        self.invalid_value = invalid_value
        self.expected_type = expected_type


class ExportError(HospitalAccreditationError):
    """导出异常"""

    def __init__(
        self,
        message: str,
        export_format: Optional[str] = None,
        output_path: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        details = details or {}
        if export_format:
            details["export_format"] = export_format
        if output_path:
            details["output_path"] = output_path
        super().__init__(
            message=message,
            code="EXPORT_ERROR",
            details=details,
        )
        self.export_format = export_format
        self.output_path = output_path


class DocumentGenerationError(HospitalAccreditationError):
    """文档生成异常"""

    def __init__(
        self,
        message: str,
        dimension: Optional[str] = None,
        dimension_count: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        details = details or {}
        if dimension:
            details["dimension"] = dimension
        if dimension_count is not None:
            details["dimension_count"] = dimension_count
        super().__init__(
            message=message,
            code="DOCUMENT_GENERATION_ERROR",
            details=details,
        )
        self.dimension = dimension
        self.dimension_count = dimension_count


class TemplateRenderError(HospitalAccreditationError):
    """模板渲染异常"""

    def __init__(
        self,
        message: str,
        template_name: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        details = details or {}
        if template_name:
            details["template_name"] = template_name
        super().__init__(
            message=message,
            code="TEMPLATE_RENDER_ERROR",
            details=details,
        )
        self.template_name = template_name


class RateLimitError(LLMAPIError):
    """API 限流异常"""

    def __init__(
        self,
        message: str = "API rate limit exceeded",
        retry_after: Optional[int] = None,
        **kwargs,
    ):
        details = kwargs.get("details", {})
        if retry_after is not None:
            details["retry_after"] = retry_after
        kwargs["details"] = details
        super().__init__(message, **kwargs)
        self.retry_after = retry_after


class AuthenticationError(LLMAPIError):
    """API 认证异常"""

    def __init__(
        self,
        message: str = "API authentication failed",
        **kwargs,
    ):
        super().__init__(message, **kwargs)


class NetworkError(HospitalAccreditationError):
    """网络异常"""

    def __init__(
        self,
        message: str,
        url: Optional[str] = None,
        timeout: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        details = details or {}
        if url:
            details["url"] = url
        if timeout is not None:
            details["timeout"] = timeout
        super().__init__(
            message=message,
            code="NETWORK_ERROR",
            details=details,
        )
        self.url = url
        self.timeout = timeout


# 异常映射表，用于统一处理
EXCEPTION_CODE_MAP = {
    "DATA_LOAD_ERROR": DataLoadError,
    "LLM_API_ERROR": LLMAPIError,
    "VERIFICATION_ERROR": VerificationError,
    "CONFIG_ERROR": ConfigurationError,
    "VALIDATION_ERROR": ValidationError,
    "EXPORT_ERROR": ExportError,
    "DOCUMENT_GENERATION_ERROR": DocumentGenerationError,
    "TEMPLATE_RENDER_ERROR": TemplateRenderError,
    "NETWORK_ERROR": NetworkError,
}


def get_error_class(code: str):
    """根据错误码获取异常类"""
    return EXCEPTION_CODE_MAP.get(code, HospitalAccreditationError)
