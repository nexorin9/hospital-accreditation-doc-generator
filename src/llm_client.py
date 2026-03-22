"""LLM API 集成模块 - 支持 OpenAI/Claude/本地模型"""
import os
import time
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Generator, Any
from dotenv import load_dotenv

logger = logging.getLogger(__name__)
load_dotenv()


@dataclass
class LLMResponse:
    """LLM 响应封装"""
    content: str
    model: str
    usage: dict
    raw_response: Any = None


class LLMClient(ABC):
    """LLM 客户端基类"""

    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        self.api_key = api_key
        self.base_url = base_url

    @abstractmethod
    def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs
    ) -> LLMResponse:
        """生成文本"""
        pass

    @abstractmethod
    def generate_streaming(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs
    ) -> Generator[str, None, None]:
        """流式生成文本"""
        pass

    def _retry_with_backoff(
        self,
        func,
        max_retries: int = 3,
        initial_delay: float = 1.0,
        backoff_factor: float = 2.0,
    ) -> Any:
        """指数退避重试"""
        delay = initial_delay
        last_exception = None

        for attempt in range(max_retries):
            try:
                return func()
            except Exception as e:
                last_exception = e
                if attempt < max_retries - 1:
                    logger.warning(
                        f"Attempt {attempt + 1} failed: {e}. Retrying in {delay}s..."
                    )
                    time.sleep(delay)
                    delay *= backoff_factor
                else:
                    logger.error(f"All {max_retries} attempts failed")

        raise last_exception


class OpenAIClient(LLMClient):
    """OpenAI API 客户端"""

    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        super().__init__(api_key, base_url)
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.base_url = base_url or os.getenv("OPENAI_BASE_URL")
        self._client = None

    def _get_client(self):
        """延迟初始化 OpenAI 客户端"""
        if self._client is None:
            try:
                from openai import OpenAI
                self._client = OpenAI(
                    api_key=self.api_key,
                    base_url=self.base_url,
                )
            except ImportError:
                raise ImportError("openai package not installed. Run: pip install openai")
        return self._client

    def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs
    ) -> LLMResponse:
        """调用 OpenAI API 生成文本"""
        def _call():
            client = self._get_client()
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            model_name = model or os.getenv("LLM_MODEL_DEFAULT", "gpt-4o")
            response = client.chat.completions.create(
                model=model_name,
                messages=messages,
                **kwargs
            )
            return response

        response = self._retry_with_backoff(_call)
        return LLMResponse(
            content=response.choices[0].message.content,
            model=response.model,
            usage={
                "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                "completion_tokens": response.usage.completion_tokens if response.usage else 0,
                "total_tokens": response.usage.total_tokens if response.usage else 0,
            },
            raw_response=response,
        )

    def generate_streaming(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs
    ) -> Generator[str, None, None]:
        """流式调用 OpenAI API"""
        client = self._get_client()
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        model_name = model or os.getenv("LLM_MODEL_DEFAULT", "gpt-4o")
        response = client.chat.completions.create(
            model=model_name,
            messages=messages,
            stream=True,
            **kwargs
        )

        for chunk in response:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content


class AnthropicClient(LLMClient):
    """Anthropic (Claude) API 客户端"""

    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        super().__init__(api_key, base_url)
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        self.base_url = base_url or os.getenv("ANTHROPIC_BASE_URL")
        self._client = None

    def _get_client(self):
        """延迟初始化 Anthropic 客户端"""
        if self._client is None:
            try:
                from anthropic import Anthropic
                self._client = Anthropic(
                    api_key=self.api_key,
                    base_url=self.base_url,
                )
            except ImportError:
                raise ImportError("anthropic package not installed. Run: pip install anthropic")
        return self._client

    def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs
    ) -> LLMResponse:
        """调用 Anthropic API 生成文本"""
        def _call():
            client = self._get_client()
            model_name = model or os.getenv("ANTHROPIC_MODEL_DEFAULT", "claude-3-5-sonnet-20241022")

            response = client.messages.create(
                model=model_name,
                max_tokens=kwargs.get("max_tokens", 4096),
                system=system_prompt or "",
                messages=[{"role": "user", "content": prompt}],
                **kwargs
            )
            return response

        response = self._retry_with_backoff(_call)
        return LLMResponse(
            content=response.content[0].text,
            model=response.model,
            usage={
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            },
            raw_response=response,
        )

    def generate_streaming(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs
    ) -> Generator[str, None, None]:
        """流式调用 Anthropic API"""
        client = self._get_client()
        model_name = model or os.getenv("ANTHROPIC_MODEL_DEFAULT", "claude-3-5-sonnet-20241022")

        with client.messages.stream(
            model=model_name,
            max_tokens=kwargs.get("max_tokens", 4096),
            system=system_prompt or "",
            messages=[{"role": "user", "content": prompt}],
            **kwargs
        ) as stream:
            for text in stream.text_stream:
                yield text


class LocalModelClient(LLMClient):
    """本地 LLM 客户端（如 Ollama）"""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        default_model: str = "qwen-plus"
    ):
        super().__init__(api_key, base_url)
        self.base_url = base_url or os.getenv("LOCAL_MODEL_BASE_URL", "http://localhost:11434/v1")
        self.api_key = api_key or os.getenv("LOCAL_MODEL_API_KEY", "ollama")  # OLLama 不需要真实 key
        self.default_model = default_model

    def _get_client(self):
        """初始化本地模型客户端"""
        try:
            from openai import OpenAI
            return OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
            )
        except ImportError:
            raise ImportError("openai package not installed. Run: pip install openai")

    def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs
    ) -> LLMResponse:
        """调用本地模型生成文本"""
        def _call():
            client = self._get_client()
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            model_name = model or self.default_model
            response = client.chat.completions.create(
                model=model_name,
                messages=messages,
                **kwargs
            )
            return response

        response = self._retry_with_backoff(_call)
        return LLMResponse(
            content=response.choices[0].message.content,
            model=response.model,
            usage={
                "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                "completion_tokens": response.usage.completion_tokens if response.usage else 0,
                "total_tokens": response.usage.total_tokens if response.usage else 0,
            },
            raw_response=response,
        )

    def generate_streaming(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs
    ) -> Generator[str, None, None]:
        """流式调用本地模型"""
        client = self._get_client()
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        model_name = model or self.default_model
        response = client.chat.completions.create(
            model=model_name,
            messages=messages,
            stream=True,
            **kwargs
        )

        for chunk in response:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content


def create_llm_client(
    provider: str = "openai",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> LLMClient:
    """工厂函数：根据 provider 创建 LLM 客户端"""
    providers = {
        "openai": OpenAIClient,
        "anthropic": AnthropicClient,
        "claude": AnthropicClient,  # Claude 是 Anthropic 的别名
        "local": LocalModelClient,
    }

    if provider not in providers:
        raise ValueError(
            f"Unknown provider: {provider}. Supported: {list(providers.keys())}"
        )

    return providers[provider](api_key=api_key, base_url=base_url)


def generate_text(
    prompt: str,
    system_prompt: Optional[str] = None,
    model: Optional[str] = None,
    provider: str = "openai",
) -> LLMResponse:
    """便捷函数：直接生成文本"""
    client = create_llm_client(provider)
    return client.generate_text(prompt, system_prompt, model)


def generate_streaming(
    prompt: str,
    system_prompt: Optional[str] = None,
    model: Optional[str] = None,
    provider: str = "openai",
) -> Generator[str, None, None]:
    """便捷函数：流式生成文本"""
    client = create_llm_client(provider)
    return client.generate_streaming(prompt, system_prompt, model)