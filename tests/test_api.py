"""FastAPI API 单元测试"""
import pytest
from fastapi.testclient import TestClient

from src.api import create_api_app, app, parse_indicators_api, generate_mock_document


@pytest.fixture
def client():
    """创建测试客户端"""
    api_app = create_api_app()
    return TestClient(api_app)


class TestHealthEndpoint:
    """健康检查端点测试"""

    def test_health_check(self, client):
        """测试健康检查接口"""
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["service"] == "hospital-accreditation-api"
        assert data["version"] == "1.0.0"


class TestGenerateEndpoint:
    """生成文档端点测试"""

    def test_generate_with_indicators(self, client):
        """测试带指标数据的生成请求"""
        request_data = {
            "indicators": [
                {"dimension": "medical_quality", "indicator": "平均住院日", "value": 7.5, "unit": "天"},
                {"dimension": "medical_quality", "indicator": "药占比", "value": 30.5, "unit": "%"},
            ],
            "dimensions": "medical_quality",
            "model": "gpt-4o",
            "provider": "openai"
        }
        response = client.post("/api/generate", json=request_data)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "document" in data
        assert "dimensions" in data
        assert data["mock"] is True  # 无真实 API key，应为 mock

    def test_generate_all_dimensions(self, client):
        """测试生成全部维度"""
        request_data = {
            "indicators": [
                {"dimension": "medical_quality", "indicator": "平均住院日", "value": 7.5, "unit": "天"},
                {"dimension": "nursing", "indicator": "床护比", "value": 1.2, "unit": ""},
            ],
            "dimensions": "all"
        }
        response = client.post("/api/generate", json=request_data)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "medical_quality" in data["dimensions"] or "nursing" in data["dimensions"]

    def test_generate_empty_indicators(self, client):
        """测试空指标数据"""
        request_data = {
            "indicators": [],
            "dimensions": "medical_quality"
        }
        response = client.post("/api/generate", json=request_data)
        assert response.status_code == 400

    def test_generate_indicators_json(self, client):
        """测试 JSON 字符串格式的指标数据"""
        import json
        indicators_json = json.dumps([
            {"dimension": "medical_quality", "indicator": "手术量", "value": 5000, "unit": "例"}
        ])
        request_data = {
            "indicators_json": indicators_json,
            "dimensions": "medical_quality"
        }
        response = client.post("/api/generate", json=request_data)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True


class TestVerifyEndpoint:
    """校验文档端点测试"""

    def test_verify_document(self, client):
        """测试文档校验"""
        request_data = {
            "document": "平均住院日为7.5天，药占比为30.5%。",
            "indicators": [
                {"indicator": "平均住院日", "value": 7.5},
                {"indicator": "药占比", "value": 30.5},
            ],
            "tolerance": 0.01
        }
        response = client.post("/api/verify", json=request_data)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "summary" in data
        assert "text_report" in data
        assert "html_report" in data
        assert "json_report" in data
        # 验证一致率
        assert data["summary"]["consistency_rate"] == 100.0

    def test_verify_empty_document(self, client):
        """测试空文档"""
        request_data = {
            "document": "",
            "indicators": [{"indicator": "平均住院日", "value": 7.5}]
        }
        response = client.post("/api/verify", json=request_data)
        assert response.status_code == 400

    def test_verify_empty_indicators(self, client):
        """测试空指标"""
        request_data = {
            "document": "这是一个测试文档",
            "indicators": []
        }
        response = client.post("/api/verify", json=request_data)
        assert response.status_code == 400

    def test_verify_detects_mismatch(self, client):
        """测试校验能检测到偏差"""
        request_data = {
            "document": "平均住院日为10天，药占比为50%。",
            "indicators": [
                {"indicator": "平均住院日", "value": 7.5},
                {"indicator": "药占比", "value": 30.5},
            ],
            "tolerance": 0.01
        }
        response = client.post("/api/verify", json=request_data)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        # 应该检测到不一致
        assert data["summary"]["inconsistent"] > 0


class TestPipelineEndpoint:
    """完整流程端点测试"""

    def test_pipeline(self, client):
        """测试完整流程"""
        request_data = {
            "indicators": [
                {"dimension": "medical_quality", "indicator": "平均住院日", "value": 7.5, "unit": "天"},
                {"dimension": "medical_quality", "indicator": "药占比", "value": 30.5, "unit": "%"},
            ],
            "dimensions": "medical_quality"
        }
        response = client.post("/api/pipeline", json=request_data)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "document" in data
        assert "verification_html" in data
        assert "summary" in data
        assert data["mock"] is True

    def test_pipeline_all_dimensions(self, client):
        """测试多维度完整流程"""
        request_data = {
            "indicators": [
                {"dimension": "medical_quality", "indicator": "平均住院日", "value": 7.5},
                {"dimension": "nursing", "indicator": "床护比", "value": 1.2},
                {"dimension": "infection_control", "indicator": "院感发生率", "value": 1.5},
                {"dimension": "medical_safety", "indicator": "不良事件报告率", "value": 2.0},
            ],
            "dimensions": "all"
        }
        response = client.post("/api/pipeline", json=request_data)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True


class TestRateLimitEndpoint:
    """限流端点测试"""

    def test_rate_limit_status(self, client):
        """测试限流状态查询"""
        response = client.get("/api/rate-limit-status")
        assert response.status_code == 200
        data = response.json()
        assert "ip" in data
        assert "requests_last_minute" in data
        assert "limit" in data


class TestParseIndicatorsApi:
    """指标解析辅助函数测试"""

    def test_parse_indicators_list(self):
        """测试列表格式"""
        data = {
            "indicators": [
                {"indicator": "平均住院日", "value": 7.5, "dimension": "medical_quality"}
            ]
        }
        result = parse_indicators_api(data)
        assert len(result) == 1
        assert result[0]["indicator"] == "平均住院日"
        assert result[0]["value"] == 7.5

    def test_parse_indicators_json(self):
        """测试 JSON 字符串格式"""
        import json
        data = {
            "indicators_json": json.dumps([
                {"indicator": "手术量", "value": 5000}
            ])
        }
        result = parse_indicators_api(data)
        assert len(result) == 1
        assert result[0]["indicator"] == "手术量"

    def test_parse_indicators_by_dimension(self):
        """测试按维度解析"""
        import json
        data = {
            "indicators_medical_quality": json.dumps([
                {"indicator": "药占比", "value": 30.5}
            ])
        }
        result = parse_indicators_api(data)
        assert len(result) == 1
        assert result[0]["dimension"] == "medical_quality"


class TestMockDocumentGeneration:
    """模拟文档生成测试"""

    def test_generate_mock_document(self):
        """测试模拟文档生成"""
        indicators = [
            {"dimension": "medical_quality", "indicator": "平均住院日", "value": 7.5, "unit": "天"},
            {"dimension": "medical_quality", "indicator": "药占比", "value": 30.5, "unit": "%"},
        ]
        dimensions = ["medical_quality"]
        result = generate_mock_document(indicators, dimensions)
        assert "医院等级评审材料" in result
        assert "平均住院日" in result
        assert "7.5" in result
        assert "医疗质量" in result

    def test_generate_mock_document_multiple_dimensions(self):
        """测试多维度模拟文档"""
        indicators = [
            {"dimension": "medical_quality", "indicator": "平均住院日", "value": 7.5},
            {"dimension": "nursing", "indicator": "床护比", "value": 1.2},
        ]
        dimensions = ["medical_quality", "nursing"]
        result = generate_mock_document(indicators, dimensions)
        assert "医疗质量" in result
        assert "护理管理" in result


class TestAPIImport:
    """API 导入测试"""

    def test_api_module_import(self):
        """测试 API 模块可以正常导入"""
        from src.api import app, create_api_app
        assert app is not None
        assert create_api_app is not None

    def test_api_has_required_routes(self):
        """测试 API 包含所有必需的路由"""
        from src.api import create_api_app
        api_app = create_api_app()
        routes = [route.path for route in api_app.routes]
        assert "/api/health" in routes
        assert "/api/generate" in routes
        assert "/api/verify" in routes
        assert "/api/pipeline" in routes

    def test_api_docs_available(self):
        """测试 API 文档页面可访问"""
        from src.api import create_api_app
        api_app = create_api_app()
        client = TestClient(api_app)
        response = client.get("/docs")
        assert response.status_code == 200

    def test_api_redoc_available(self):
        """测试 ReDoc 页面可访问"""
        from src.api import create_api_app
        api_app = create_api_app()
        client = TestClient(api_app)
        response = client.get("/redoc")
        assert response.status_code == 200
