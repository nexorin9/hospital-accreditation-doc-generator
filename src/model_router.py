"""多语言模型路由模块 - 根据任务复杂度、语言、预算自动选择最合适的 LLM"""
import re
import logging
from dataclasses import dataclass
from typing import Optional, Union
import os

logger = logging.getLogger(__name__)


# 模型成本配置（每 1K token 的成本，单位：美元）
MODEL_COSTS = {
    # OpenAI 模型
    "gpt-4o": {"input": 0.005, "output": 0.015, "max_tokens": 128000},
    "gpt-4o-mini": {"input": 0.00015, "output": 0.0006, "max_tokens": 128000},
    "gpt-4-turbo": {"input": 0.01, "output": 0.03, "max_tokens": 128000},
    "gpt-4": {"input": 0.03, "output": 0.06, "max_tokens": 128000},
    "gpt-3.5-turbo": {"input": 0.0005, "output": 0.0015, "max_tokens": 16385},
    # Anthropic 模型
    "claude-3-5-sonnet-20241022": {"input": 0.003, "output": 0.015, "max_tokens": 200000},
    "claude-3-5-haiku-20241022": {"input": 0.0008, "output": 0.004, "max_tokens": 200000},
    "claude-3-opus-20240229": {"input": 0.015, "output": 0.075, "max_tokens": 200000},
    "claude-3-sonnet-20240229": {"input": 0.003, "output": 0.015, "max_tokens": 200000},
    "claude-3-haiku-20240307": {"input": 0.00025, "output": 0.00125, "max_tokens": 200000},
    # 本地/开源模型（成本极低，假设免费）
    "qwen-plus": {"input": 0.0, "output": 0.0, "max_tokens": 32000},
    "qwen-turbo": {"input": 0.0, "output": 0.0, "max_tokens": 32000},
    "qwen-long": {"input": 0.0, "output": 0.0, "max_tokens": 32000},
    "deepseek-v3": {"input": 0.0, "output": 0.0, "max_tokens": 64000},
    "yi-large": {"input": 0.0, "output": 0.0, "max_tokens": 32000},
    "glm-4": {"input": 0.0, "output": 0.0, "max_tokens": 32000},
}

# 模型提供商映射
MODEL_PROVIDERS = {
    "gpt-4o": "openai",
    "gpt-4o-mini": "openai",
    "gpt-4-turbo": "openai",
    "gpt-4": "openai",
    "gpt-3.5-turbo": "openai",
    "claude-3-5-sonnet-20241022": "anthropic",
    "claude-3-5-haiku-20241022": "anthropic",
    "claude-3-opus-20240229": "anthropic",
    "claude-3-sonnet-20240229": "anthropic",
    "claude-3-haiku-20240307": "anthropic",
    "qwen-plus": "local",
    "qwen-turbo": "local",
    "qwen-long": "local",
    "deepseek-v3": "local",
    "yi-large": "local",
    "glm-4": "local",
}

# 复杂任务使用的模型
COMPLEX_MODELS = ["gpt-4o", "claude-3-5-sonnet-20241022", "claude-3-opus-20240229"]
# 简单任务使用的模型
SIMPLE_MODELS = ["gpt-4o-mini", "claude-3-5-haiku-20241022", "qwen-plus", "gpt-3.5-turbo"]
# 中文优化的模型
CHINESE_MODELS = ["qwen-plus", "qwen-turbo", "qwen-long", "yi-large", "glm-4", "deepseek-v3"]
# 英文优化的模型
ENGLISH_MODELS = ["gpt-4o", "gpt-4o-mini", "claude-3-5-sonnet-20241022"]


@dataclass
class RouterConfig:
    """路由配置"""
    max_budget: Optional[float] = None  # 最大预算（美元）
    prefer_provider: Optional[str] = None  # 偏好提供商（openai/anthropic/local）
    prefer_chinese: bool = False  # 是否优先选择中文模型
    complexity_threshold: int = 10  # 指标数量阈值，超过则认为复杂
    max_tokens: int = 4000  # 最大输出 token 数


@dataclass
class ModelInfo:
    """模型信息"""
    name: str
    provider: str
    is_suitable: bool
    estimated_cost: float
    reason: str


class ModelRouter:
    """多语言模型路由器"""

    def __init__(self, config: Optional[RouterConfig] = None):
        self.config = config or RouterConfig()
        self._load_env_config()

    def _load_env_config(self):
        """从环境变量加载配置"""
        if os.getenv("LLM_MODEL_DEFAULT"):
            self.default_model = os.getenv("LLM_MODEL_DEFAULT")
        else:
            self.default_model = "gpt-4o"

        if os.getenv("MAX_BUDGET"):
            try:
                self.config.max_budget = float(os.getenv("MAX_BUDGET"))
            except ValueError:
                pass

        if os.getenv("PREFER_PROVIDER"):
            self.config.prefer_provider = os.getenv("PREFER_PROVIDER")

        if os.getenv("PREFER_CHINESE", "").lower() in ("1", "true", "yes"):
            self.config.prefer_chinese = True

    def route_by_complexity(
        self,
        indicators: Union[list, dict],
        budget: Optional[float] = None,
    ) -> str:
        """
        根据指标数据量和预算选择最合适的模型

        Args:
            indicators: 指标数据（list 或 dict）
            budget: 可选，最大预算（美元）

        Returns:
            推荐的模型名称
        """
        # 计算复杂度
        num_indicators = len(indicators) if isinstance(indicators, (list, dict)) else 1
        budget = budget or self.config.max_budget

        # 简单任务（指标少、预算有限）
        if num_indicators <= self.config.complexity_threshold:
            if budget is not None and budget < 0.01:
                # 超低预算，使用免费模型
                logger.info(f"Low budget ({budget}), selecting free local model")
                return self._select_local_model()

            # 正常简单任务
            suitable = [m for m in SIMPLE_MODELS if self._is_model_available(m)]
            if suitable:
                return suitable[0]

        # 复杂任务
        suitable = [m for m in COMPLEX_MODELS if self._is_model_available(m)]
        if suitable:
            return suitable[0]

        # 默认
        return self.default_model

    def route_by_language(self, content: str) -> str:
        """
        根据内容语言选择最合适的模型

        Args:
            content: 输入内容

        Returns:
            推荐的模型名称
        """
        # 检测语言
        chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', content))
        total_chars = len(content) if content else 1
        chinese_ratio = chinese_chars / total_chars

        # 高中文比例，优先选择中文模型
        if chinese_ratio > 0.3 or self.config.prefer_chinese:
            suitable = [m for m in CHINESE_MODELS if self._is_model_available(m)]
            if suitable:
                logger.info(f"High Chinese content ({chinese_ratio:.2%}), selecting {suitable[0]}")
                return suitable[0]

        # 英文内容
        suitable = [m for m in ENGLISH_MODELS if self._is_model_available(m)]
        if suitable:
            return suitable[0]

        return self.default_model

    def cost_estimator(
        self,
        indicators: Union[list, dict],
        model: Optional[str] = None,
        prompt_tokens_multiplier: float = 1.0,
    ) -> float:
        """
        估算 API 调用成本

        Args:
            indicators: 指标数据
            model: 模型名称（默认使用路由选择的模型）
            prompt_tokens_multiplier: prompt token 估算乘数（相对于指标数量的倍数）

        Returns:
            估算成本（美元）
        """
        if model is None:
            model = self.route_by_complexity(indicators)

        if model not in MODEL_COSTS:
            logger.warning(f"Unknown model {model}, using default cost")
            return 0.01

        model_info = MODEL_COSTS[model]

        # 估算 token 数量
        num_indicators = len(indicators) if isinstance(indicators, (list, dict)) else 1
        # 假设每个指标平均约 50 tokens 的 prompt
        estimated_prompt_tokens = num_indicators * 50 * prompt_tokens_multiplier
        # 假设平均输出 500 tokens
        estimated_output_tokens = 500

        # 计算成本
        cost = (
            estimated_prompt_tokens / 1000 * model_info["input"] +
            estimated_output_tokens / 1000 * model_info["output"]
        )

        logger.debug(
            f"Cost estimate for {model}: "
            f"{estimated_prompt_tokens} prompt + {estimated_output_tokens} output = ${cost:.6f}"
        )

        return cost

    def fallback_model(self, original_model: str) -> str:
        """
        获取降级模型

        Args:
            original_model: 原模型名称

        Returns:
            降级后的模型名称
        """
        # 降级路径映射
        fallback_map = {
            "gpt-4o": "gpt-4o-mini",
            "gpt-4o-mini": "gpt-3.5-turbo",
            "gpt-4-turbo": "gpt-4o-mini",
            "gpt-4": "gpt-4-turbo",
            "claude-3-5-sonnet-20241022": "claude-3-5-haiku-20241022",
            "claude-3-5-haiku-20241022": "claude-3-haiku-20240307",
            "claude-3-opus-20240229": "claude-3-5-sonnet-20241022",
            "claude-3-sonnet-20240229": "claude-3-haiku-20240307",
        }

        fallback = fallback_map.get(original_model)
        if fallback and self._is_model_available(fallback):
            logger.info(f"Falling back from {original_model} to {fallback}")
            return fallback

        # 最后降级到本地免费模型
        local = self._select_local_model()
        if local:
            logger.info(f"Falling back to local model: {local}")
            return local

        # 绝对保底
        return "gpt-3.5-turbo"

    def truncate_or_summarize(
        self,
        text: str,
        model: Optional[str] = None,
        max_ratio: float = 0.9,
    ) -> str:
        """
        对超长输入进行截断或摘要

        Args:
            text: 输入文本
            model: 模型名称（用于获取 max_tokens）
            max_ratio: 最大使用比例

        Returns:
            处理后的文本
        """
        model = model or self.default_model

        if model not in MODEL_COSTS:
            max_tokens = 32000
        else:
            max_tokens = MODEL_COSTS[model]["max_tokens"]

        # 估算字符数（假设 1 token ≈ 2 字符）
        estimated_tokens = len(text) // 2
        limit = int(max_tokens * max_ratio)

        if estimated_tokens <= limit:
            return text

        # 截断到限制
        truncated = text[:limit * 2]
        logger.warning(
            f"Text truncated from ~{estimated_tokens} to ~{limit} tokens "
            f"for model {model}"
        )

        # 添加截断标记
        return truncated + "\n\n[内容已截断，超出模型处理限制]"

    def suggest_model(
        self,
        indicators: Union[list, dict],
        content: Optional[str] = None,
        budget: Optional[float] = None,
    ) -> ModelInfo:
        """
        综合考虑多个因素，给出最佳模型建议

        Args:
            indicators: 指标数据
            content: 可选，额外的内容文本（用于语言检测）
            budget: 可选，最大预算

        Returns:
            ModelInfo 对象，包含推荐模型及其原因
        """
        model_by_complexity = self.route_by_complexity(indicators, budget)
        estimated_cost = self.cost_estimator(indicators, model_by_complexity)

        # 语言检测
        language_hint = ""
        if content:
            model_by_lang = self.route_by_language(content)
            language_hint = f", language model: {model_by_lang}"

        # 预算检查
        if budget and estimated_cost > budget:
            fallback = self.fallback_model(model_by_complexity)
            fallback_cost = self.cost_estimator(indicators, fallback)
            if fallback_cost <= budget:
                logger.warning(
                    f"Selected model {model_by_complexity} exceeds budget "
                    f"(${estimated_cost:.4f} > ${budget:.4f}), falling back"
                )
                return ModelInfo(
                    name=fallback,
                    provider=MODEL_PROVIDERS.get(fallback, "unknown"),
                    is_suitable=True,
                    estimated_cost=fallback_cost,
                    reason=f"Within budget (${fallback_cost:.4f} <= ${budget:.4f})",
                )

        return ModelInfo(
            name=model_by_complexity,
            provider=MODEL_PROVIDERS.get(model_by_complexity, "unknown"),
            is_suitable=True,
            estimated_cost=estimated_cost,
            reason=f"Complexity-based selection{language_hint}",
        )

    def _is_model_available(self, model: str) -> bool:
        """检查模型是否可用（环境变量或 API key 配置）"""
        provider = MODEL_PROVIDERS.get(model, "")

        if provider == "openai":
            return bool(os.getenv("OPENAI_API_KEY"))
        elif provider == "anthropic":
            return bool(os.getenv("ANTHROPIC_API_KEY"))
        elif provider == "local":
            return True  # 本地模型默认可用

        return False

    def _select_local_model(self) -> Optional[str]:
        """选择一个可用的本地模型"""
        for model in CHINESE_MODELS:
            if self._is_model_available(model):
                return model

        # 如果没有配置本地模型，返回一个默认的
        return "qwen-plus"

    def list_available_models(self) -> list[str]:
        """列出所有可用模型"""
        available = []
        for model in MODEL_COSTS:
            if self._is_model_available(model):
                available.append(model)
        return available

    def get_model_info(self, model: str) -> Optional[dict]:
        """获取模型详细信息"""
        if model not in MODEL_COSTS:
            return None

        return {
            "name": model,
            "provider": MODEL_PROVIDERS.get(model, "unknown"),
            "input_cost": MODEL_COSTS[model]["input"],
            "output_cost": MODEL_COSTS[model]["output"],
            "max_tokens": MODEL_COSTS[model]["max_tokens"],
            "available": self._is_model_available(model),
        }


def create_router(config: Optional[RouterConfig] = None) -> ModelRouter:
    """创建路由器实例的便捷函数"""
    return ModelRouter(config)
