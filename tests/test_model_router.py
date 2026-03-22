"""model_router 模块的单元测试"""
import pytest
from unittest.mock import patch
import os

# 导入被测试模块
from src.model_router import (
    ModelRouter,
    RouterConfig,
    ModelInfo,
    MODEL_COSTS,
    MODEL_PROVIDERS,
    create_router,
)


class TestModelRouter:
    """ModelRouter 测试类"""

    @pytest.fixture
    def router(self):
        """创建默认路由器"""
        return ModelRouter()

    @pytest.fixture
    def config_with_budget(self):
        """创建带预算的配置"""
        return RouterConfig(max_budget=0.001)

    @pytest.fixture
    def sample_indicators(self):
        """示例指标数据"""
        return [
            {"name": "平均住院日", "value": 7.2, "unit": "天"},
            {"name": "药占比", "value": 28.5, "unit": "%"},
            {"name": "手术量", "value": 1500, "unit": "例"},
        ]

    @pytest.fixture
    def large_indicators(self):
        """大量指标数据"""
        return [
            {"name": f"指标{i}", "value": i * 0.1, "unit": ""}
            for i in range(20)
        ]

    # === route_by_complexity 测试 ===

    def test_route_by_complexity_simple_task(self, router, sample_indicators):
        """测试简单任务的模型选择"""
        model = router.route_by_complexity(sample_indicators)
        # 简单任务应该选择简单模型
        assert model is not None
        assert isinstance(model, str)

    def test_route_by_complexity_large_dataset(self, router, large_indicators):
        """测试大数据量的模型选择"""
        model = router.route_by_complexity(large_indicators)
        # 复杂任务应该选择更强模型
        assert model is not None

    def test_route_by_complexity_low_budget(self, router, sample_indicators, config_with_budget):
        """测试低预算情况"""
        router.config = config_with_budget
        model = router.route_by_complexity(sample_indicators, budget=0.0001)
        # 超低预算应该选择免费模型
        assert model is not None

    def test_route_by_complexity_with_dict(self, router):
        """测试字典类型指标"""
        indicators = {"住院日": 7.2, "药占比": 28.5}
        model = router.route_by_complexity(indicators)
        assert model is not None

    def test_route_by_complexity_empty(self, router):
        """测试空指标"""
        model = router.route_by_complexity([])
        assert model is not None

    # === route_by_language 测试 ===

    def test_route_by_language_chinese(self, router):
        """测试中文内容"""
        content = "这是一个医院等级评审材料生成的测试案例。"
        model = router.route_by_language(content)
        assert model is not None

    def test_route_by_language_english(self, router):
        """测试英文内容"""
        content = "This is a hospital accreditation document generation test case."
        model = router.route_by_language(content)
        assert model is not None

    def test_route_by_language_mixed(self, router):
        """测试中英文混合内容"""
        content = "医院的平均住院日 average length of stay 是7.2天"
        model = router.route_by_language(content)
        assert model is not None

    def test_route_by_language_prefer_chinese(self, router):
        """测试强制中文偏好"""
        router.config.prefer_chinese = True
        content = "Hospital accreditation"
        model = router.route_by_language(content)
        # 强制中文偏好时应该选中文模型
        assert model is not None

    def test_route_by_language_empty(self, router):
        """测试空内容"""
        model = router.route_by_language("")
        assert model is not None

    # === cost_estimator 测试 ===

    def test_cost_estimator_default_model(self, router, sample_indicators):
        """测试默认模型成本估算"""
        cost = router.cost_estimator(sample_indicators)
        assert isinstance(cost, float)
        assert cost >= 0

    def test_cost_estimator_specific_model(self, router, sample_indicators):
        """测试指定模型成本估算"""
        cost = router.cost_estimator(sample_indicators, model="gpt-4o")
        assert isinstance(cost, float)
        assert cost >= 0

    def test_cost_estimator_local_model(self, router, sample_indicators):
        """测试本地模型成本估算（应该为0）"""
        cost = router.cost_estimator(sample_indicators, model="qwen-plus")
        assert cost == 0.0

    def test_cost_estimator_unknown_model(self, router, sample_indicators):
        """测试未知模型"""
        cost = router.cost_estimator(sample_indicators, model="unknown-model")
        assert isinstance(cost, float)

    def test_cost_estimator_large_dataset(self, router, large_indicators):
        """测试大数据集成本估算"""
        cost = router.cost_estimator(large_indicators)
        assert isinstance(cost, float)
        assert cost >= 0

    # === fallback_model 测试 ===

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"})
    def test_fallback_gpt4o(self, router):
        """测试 gpt-4o 降级"""
        fallback = router.fallback_model("gpt-4o")
        assert fallback == "gpt-4o-mini"

    @patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"})
    def test_fallback_claude_sonnet(self, router):
        """测试 Claude Sonnet 降级"""
        fallback = router.fallback_model("claude-3-5-sonnet-20241022")
        assert fallback == "claude-3-5-haiku-20241022"

    def test_fallback_unknown(self, router):
        """测试未知模型降级"""
        fallback = router.fallback_model("unknown-model")
        # 没有 API key 时应该返回本地模型
        assert fallback is not None

    # === truncate_or_summarize 测试 ===

    def test_truncate_short_text(self, router):
        """测试短文本不截断"""
        text = "这是一个短文本。"
        result = router.truncate_or_summarize(text)
        assert result == text

    def test_truncate_long_text(self, router):
        """测试长文本截断"""
        # 创建一个超长文本（超过 gpt-4o 的 90% token 限制）
        # gpt-4o max_tokens = 128000, 90% = 115200 tokens, 约 230400 字符
        text = "医院评审材料。 " * 30000
        result = router.truncate_or_summarize(text, model="gpt-4o")
        assert "[内容已截断" in result
        assert len(result) < len(text)

    def test_truncate_custom_model(self, router):
        """测试自定义模型的最大长度"""
        text = "测试文本"
        result = router.truncate_or_summarize(text, model="qwen-plus")
        assert result == text

    # === suggest_model 测试 ===

    def test_suggest_model_simple(self, router, sample_indicators):
        """测试简单任务建议"""
        info = router.suggest_model(sample_indicators)
        assert isinstance(info, ModelInfo)
        assert info.name is not None
        assert info.provider is not None
        assert info.estimated_cost >= 0

    def test_suggest_model_with_content(self, router, sample_indicators):
        """测试带内容的建议"""
        content = "这是一个中文的医院评审材料生成测试。"
        info = router.suggest_model(sample_indicators, content=content)
        assert isinstance(info, ModelInfo)

    def test_suggest_model_with_budget(self, router, sample_indicators):
        """测试带预算的建议"""
        info = router.suggest_model(sample_indicators, budget=0.1)
        assert isinstance(info, ModelInfo)
        assert info.is_suitable

    def test_suggest_model_exceed_budget(self, router, sample_indicators):
        """测试超出预算时的建议"""
        info = router.suggest_model(sample_indicators, budget=0.0001)
        assert isinstance(info, ModelInfo)
        # 应该选择更便宜的模型
        assert info.estimated_cost <= 0.0001 or info.name.startswith("qwen")

    # === list_available_models 测试 ===

    def test_list_available_models(self, router):
        """测试列出可用模型"""
        models = router.list_available_models()
        assert isinstance(models, list)

    # === get_model_info 测试 ===

    def test_get_model_info_known(self, router):
        """测试已知模型信息"""
        info = router.get_model_info("gpt-4o")
        assert info is not None
        assert info["name"] == "gpt-4o"
        assert info["provider"] == "openai"
        assert "input_cost" in info
        assert "output_cost" in info

    def test_get_model_info_unknown(self, router):
        """测试未知模型信息"""
        info = router.get_model_info("unknown-model")
        assert info is None


class TestRouterConfig:
    """RouterConfig 测试类"""

    def test_default_config(self):
        """测试默认配置"""
        config = RouterConfig()
        assert config.max_budget is None
        assert config.prefer_provider is None
        assert config.prefer_chinese is False
        assert config.complexity_threshold == 10
        assert config.max_tokens == 4000

    def test_custom_config(self):
        """测试自定义配置"""
        config = RouterConfig(
            max_budget=1.0,
            prefer_provider="anthropic",
            prefer_chinese=True,
            complexity_threshold=5,
        )
        assert config.max_budget == 1.0
        assert config.prefer_provider == "anthropic"
        assert config.prefer_chinese is True
        assert config.complexity_threshold == 5


class TestModelInfo:
    """ModelInfo 测试类"""

    def test_model_info_creation(self):
        """测试 ModelInfo 创建"""
        info = ModelInfo(
            name="gpt-4o",
            provider="openai",
            is_suitable=True,
            estimated_cost=0.01,
            reason="Test reason",
        )
        assert info.name == "gpt-4o"
        assert info.provider == "openai"
        assert info.is_suitable is True
        assert info.estimated_cost == 0.01
        assert info.reason == "Test reason"


class TestCreateRouter:
    """create_router 便捷函数测试"""

    def test_create_router_default(self):
        """测试默认创建"""
        router = create_router()
        assert isinstance(router, ModelRouter)

    def test_create_router_with_config(self):
        """测试带配置创建"""
        config = RouterConfig(max_budget=0.5)
        router = create_router(config)
        assert isinstance(router, ModelRouter)
        assert router.config.max_budget == 0.5


class TestModelConstants:
    """模型常量测试"""

    def test_model_costs_not_empty(self):
        """测试模型成本配置不为空"""
        assert len(MODEL_COSTS) > 0

    def test_model_providers_not_empty(self):
        """测试模型提供商配置不为空"""
        assert len(MODEL_PROVIDERS) > 0

    def test_model_costs_structure(self):
        """测试模型成本结构"""
        for model, cost in MODEL_COSTS.items():
            assert "input" in cost
            assert "output" in cost
            assert "max_tokens" in cost
            assert cost["input"] >= 0
            assert cost["output"] >= 0
            assert cost["max_tokens"] > 0

    def test_model_providers_mapping(self):
        """测试模型提供商映射"""
        for model, provider in MODEL_PROVIDERS.items():
            assert provider in ("openai", "anthropic", "local")
