"""测试自定义异常模块"""
import pytest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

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
    get_error_class,
    EXCEPTION_CODE_MAP,
)


class TestHospitalAccreditationError:
    """测试基础异常类"""

    def test_basic_exception(self):
        """测试基础异常创建"""
        err = HospitalAccreditationError("test message")
        assert str(err) == "test message"
        assert err.message == "test message"
        assert err.code == "UNKNOWN_ERROR"

    def test_exception_with_code(self):
        """测试带错误码的异常"""
        err = HospitalAccreditationError("test", code="TEST_CODE")
        assert err.code == "TEST_CODE"

    def test_exception_with_details(self):
        """测试带详情的异常"""
        err = HospitalAccreditationError("test", details={"key": "value"})
        assert err.details == {"key": "value"}

    def test_to_dict(self):
        """测试转换为字典"""
        err = HospitalAccreditationError("test", code="TEST", details={"a": 1})
        d = err.to_dict()
        assert d["error"] == "HospitalAccreditationError"
        assert d["message"] == "test"
        assert d["code"] == "TEST"
        assert d["details"] == {"a": 1}


class TestDataLoadError:
    """测试数据加载异常"""

    def test_basic_data_load_error(self):
        """测试基础数据加载异常"""
        err = DataLoadError("Failed to load CSV")
        assert "Failed to load CSV" in str(err)
        assert err.code == "DATA_LOAD_ERROR"

    def test_data_load_error_with_file_path(self):
        """测试带文件路径的异常"""
        err = DataLoadError("File not found", file_path="/data/test.csv")
        assert err.file_path == "/data/test.csv"
        assert err.details["file_path"] == "/data/test.csv"

    def test_data_load_error_with_format(self):
        """测试带文件格式的异常"""
        err = DataLoadError("Unsupported format", file_format="xyz")
        assert err.file_format == "xyz"
        assert err.details["file_format"] == "xyz"


class TestLLMAPIError:
    """测试 LLM API 异常"""

    def test_basic_llm_error(self):
        """测试基础 LLM 异常"""
        err = LLMAPIError("API request failed")
        assert err.code == "LLM_API_ERROR"

    def test_llm_error_with_provider(self):
        """测试带 provider 的异常"""
        err = LLMAPIError("OpenAI API failed", provider="openai", model="gpt-4")
        assert err.provider == "openai"
        assert err.model == "gpt-4"

    def test_llm_error_with_status_code(self):
        """测试带状态码的异常"""
        err = LLMAPIError("Rate limited", status_code=429)
        assert err.status_code == 429


class TestVerificationError:
    """测试文档校验异常"""

    def test_basic_verification_error(self):
        """测试基础校验异常"""
        err = VerificationError("Verification failed")
        assert err.code == "VERIFICATION_ERROR"

    def test_verification_error_with_indicator_count(self):
        """测试带指标数量的异常"""
        err = VerificationError("Mismatch", indicator_count=10)
        assert err.indicator_count == 10


class TestConfigurationError:
    """测试配置异常"""

    def test_basic_config_error(self):
        """测试基础配置异常"""
        err = ConfigurationError("Invalid config")
        assert err.code == "CONFIG_ERROR"

    def test_config_error_with_key(self):
        """测试带配置键的异常"""
        err = ConfigurationError("Key not found", config_key="OPENAI_API_KEY")
        assert err.config_key == "OPENAI_API_KEY"


class TestValidationError:
    """测试验证异常"""

    def test_basic_validation_error(self):
        """测试基础验证异常"""
        err = ValidationError("Invalid value")
        assert err.code == "VALIDATION_ERROR"

    def test_validation_error_with_field(self):
        """测试带字段名的异常"""
        err = ValidationError("Must be number", field="age", expected_type="int")
        assert err.field == "age"
        assert err.expected_type == "int"


class TestExportError:
    """测试导出异常"""

    def test_basic_export_error(self):
        """测试基础导出异常"""
        err = ExportError("Export failed")
        assert err.code == "EXPORT_ERROR"

    def test_export_error_with_format(self):
        """测试带导出格式的异常"""
        err = ExportError("Format not supported", export_format="pdf")
        assert err.export_format == "pdf"


class TestDocumentGenerationError:
    """测试文档生成异常"""

    def test_basic_generation_error(self):
        """测试基础生成异常"""
        err = DocumentGenerationError("Generation failed")
        assert err.code == "DOCUMENT_GENERATION_ERROR"

    def test_generation_error_with_dimension(self):
        """测试带维度的异常"""
        err = DocumentGenerationError("Dimension failed", dimension="nursing")
        assert err.dimension == "nursing"


class TestTemplateRenderError:
    """测试模板渲染异常"""

    def test_basic_template_error(self):
        """测试基础模板异常"""
        err = TemplateRenderError("Template not found")
        assert err.code == "TEMPLATE_RENDER_ERROR"

    def test_template_error_with_name(self):
        """测试带模板名的异常"""
        err = TemplateRenderError("Render failed", template_name="medical_quality")
        assert err.template_name == "medical_quality"


class TestRateLimitError:
    """测试限流异常"""

    def test_rate_limit_error(self):
        """测试限流异常"""
        err = RateLimitError(retry_after=60)
        assert err.code == "LLM_API_ERROR"
        assert err.retry_after == 60
        assert issubclass(RateLimitError, LLMAPIError)


class TestAuthenticationError:
    """测试认证异常"""

    def test_auth_error(self):
        """测试认证异常"""
        err = AuthenticationError(provider="openai")
        assert err.code == "LLM_API_ERROR"
        assert issubclass(AuthenticationError, LLMAPIError)


class TestNetworkError:
    """测试网络异常"""

    def test_basic_network_error(self):
        """测试基础网络异常"""
        err = NetworkError("Connection timeout")
        assert err.code == "NETWORK_ERROR"

    def test_network_error_with_url(self):
        """测试带 URL 的异常"""
        err = NetworkError("Failed", url="https://api.openai.com", timeout=30)
        assert err.url == "https://api.openai.com"
        assert err.timeout == 30


class TestGetErrorClass:
    """测试 get_error_class 函数"""

    def test_get_known_error_class(self):
        """测试获取已知的错误类"""
        cls = get_error_class("DATA_LOAD_ERROR")
        assert cls is DataLoadError

    def test_get_unknown_error_class(self):
        """测试获取未知的错误类"""
        cls = get_error_class("UNKNOWN_CODE")
        assert cls is HospitalAccreditationError

    def test_all_codes_mapped(self):
        """测试所有错误码都有映射"""
        for code in EXCEPTION_CODE_MAP:
            cls = get_error_class(code)
            assert cls is not None
