"""LLM 客户端单元测试"""
import pytest
from unittest.mock import Mock, patch, MagicMock
from src.llm_client import (
    LLMClient,
    LLMResponse,
    OpenAIClient,
    AnthropicClient,
    LocalModelClient,
    create_llm_client,
    generate_text,
)


class TestLLMResponse:
    """测试 LLMResponse 数据类"""

    def test_llm_response_creation(self):
        """测试 LLMResponse 创建"""
        response = LLMResponse(
            content="测试内容",
            model="gpt-4o",
            usage={"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}
        )
        assert response.content == "测试内容"
        assert response.model == "gpt-4o"
        assert response.usage["total_tokens"] == 30


class TestOpenAIClient:
    """测试 OpenAI 客户端"""

    @patch("src.llm_client.os.getenv")
    def test_openai_client_init(self, mock_getenv):
        """测试 OpenAI 客户端初始化"""
        mock_getenv.return_value = "test-key"
        client = OpenAIClient(api_key="my-key")
        assert client.api_key == "my-key"

    @patch("src.llm_client.os.getenv")
    def test_openai_client_defaults(self, mock_getenv):
        """测试 OpenAI 客户端默认配置"""
        mock_getenv.side_effect = lambda k, d=None: {
            "OPENAI_API_KEY": "env-key",
            "OPENAI_BASE_URL": None,
            "LLM_MODEL_DEFAULT": "gpt-4o"
        }.get(k, d)
        client = OpenAIClient()
        assert client.api_key == "env-key"

    def test_openai_generate_text_mock(self):
        """测试 OpenAI 文本生成（mock）"""
        client = OpenAIClient(api_key="test-key")

        # 使用 MagicMock 并配置子对象
        mock_message = Mock()
        mock_message.content = "生成的文档内容"
        mock_choice = Mock()
        mock_choice.message = mock_message
        mock_response = Mock()
        mock_response.choices = [mock_choice]
        mock_response.model = "gpt-4o"
        mock_response.usage = Mock(
            prompt_tokens=100,
            completion_tokens=50,
            total_tokens=150
        )

        with patch.object(client, "_get_client") as mock_get_client:
            mock_get_client.return_value.chat.completions.create.return_value = mock_response

            result = client.generate_text(
                prompt="请生成一份医院评审材料",
                system_prompt="你是一个医疗文档专家",
                model="gpt-4o"
            )

            assert result.content == "生成的文档内容"
            assert result.model == "gpt-4o"
            assert result.usage["total_tokens"] == 150

    def test_openai_generate_streaming_mock(self):
        """测试 OpenAI 流式生成（mock）"""
        client = OpenAIClient(api_key="test-key")

        mock_chunk1 = Mock()
        mock_chunk1.choices = [Mock(delta=Mock(content="第一"))]

        mock_chunk2 = Mock()
        mock_chunk2.choices = [Mock(delta=Mock(content="部分"))]

        mock_chunk3 = Mock()
        mock_chunk3.choices = [Mock(delta=Mock(content="内容"))]

        with patch.object(client, "_get_client") as mock_get_client:
            mock_stream = MagicMock()
            mock_stream.__iter__ = Mock(return_value=iter([mock_chunk1, mock_chunk2, mock_chunk3]))
            mock_get_client.return_value.chat.completions.create.return_value = mock_stream

            chunks = list(client.generate_streaming(
                prompt="请生成内容",
                model="gpt-4o"
            ))

            assert chunks == ["第一", "部分", "内容"]

    def test_retry_with_backoff(self):
        """测试指数退避重试"""
        client = OpenAIClient(api_key="test-key")

        call_count = 0

        def flaky_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise Exception(f"Attempt {call_count} failed")
            return "success"

        with patch.object(client, "_get_client"):
            result = client._retry_with_backoff(flaky_func, max_retries=3, initial_delay=0.01)
            assert result == "success"
            assert call_count == 3


class TestAnthropicClient:
    """测试 Anthropic (Claude) 客户端"""

    @patch("src.llm_client.os.getenv")
    def test_anthropic_client_init(self, mock_getenv):
        """测试 Anthropic 客户端初始化"""
        mock_getenv.return_value = "test-key"
        client = AnthropicClient(api_key="my-key")
        assert client.api_key == "my-key"

    def test_anthropic_generate_text_mock(self):
        """测试 Claude 文本生成（mock）"""
        client = AnthropicClient(api_key="test-key")

        mock_response = Mock()
        mock_response.content = [Mock(text="Claude 生成的文档")]
        mock_response.model = "claude-3-5-sonnet-20241022"
        mock_response.usage = Mock(input_tokens=100, output_tokens=80)

        with patch.object(client, "_get_client") as mock_get_client:
            mock_get_client.return_value.messages.create.return_value = mock_response

            result = client.generate_text(
                prompt="请生成一份医院评审材料",
                system_prompt="你是一个医疗文档专家",
                model="claude-3-5-sonnet-20241022"
            )

            assert result.content == "Claude 生成的文档"
            assert result.model == "claude-3-5-sonnet-20241022"
            assert result.usage["output_tokens"] == 80


class TestLocalModelClient:
    """测试本地模型客户端"""

    @patch("src.llm_client.os.getenv")
    def test_local_model_client_init(self, mock_getenv):
        """测试本地模型客户端初始化"""
        mock_getenv.side_effect = lambda k, d=None: {
            "LOCAL_MODEL_BASE_URL": "http://localhost:11434/v1",
            "LOCAL_MODEL_API_KEY": "ollama"
        }.get(k, d)

        client = LocalModelClient()
        assert client.base_url == "http://localhost:11434/v1"
        assert client.default_model == "qwen-plus"

    def test_local_model_generate_text_mock(self):
        """测试本地模型文本生成（mock）"""
        client = LocalModelClient()

        mock_message = Mock()
        mock_message.content = "本地模型生成的内容"
        mock_choice = Mock()
        mock_choice.message = mock_message
        mock_response = Mock()
        mock_response.choices = [mock_choice]
        mock_response.model = "qwen-plus"
        mock_response.usage = Mock(
            prompt_tokens=50,
            completion_tokens=30,
            total_tokens=80
        )

        with patch.object(client, "_get_client") as mock_get_client:
            mock_get_client.return_value.chat.completions.create.return_value = mock_response

            result = client.generate_text(
                prompt="请生成内容",
                model="qwen-plus"
            )

            assert result.content == "本地模型生成的内容"
            assert result.model == "qwen-plus"


class TestFactoryFunction:
    """测试工厂函数"""

    def test_create_openai_client(self):
        """测试创建 OpenAI 客户端"""
        client = create_llm_client("openai", api_key="test-key")
        assert isinstance(client, OpenAIClient)

    def test_create_anthropic_client(self):
        """测试创建 Anthropic 客户端"""
        client = create_llm_client("anthropic", api_key="test-key")
        assert isinstance(client, AnthropicClient)

    def test_create_claude_client(self):
        """测试创建 Claude 客户端（Anthropic 别名）"""
        client = create_llm_client("claude", api_key="test-key")
        assert isinstance(client, AnthropicClient)

    def test_create_local_client(self):
        """测试创建本地模型客户端"""
        client = create_llm_client("local")
        assert isinstance(client, LocalModelClient)

    def test_create_unknown_provider(self):
        """测试未知 provider 抛出异常"""
        with pytest.raises(ValueError, match="Unknown provider"):
            create_llm_client("unknown")

    @patch("src.llm_client.OpenAIClient")
    def test_convenience_generate_text(self, mock_openai_class):
        """测试便捷函数 generate_text"""
        mock_instance = Mock()
        mock_instance.generate_text.return_value = LLMResponse(
            content="测试",
            model="gpt-4o",
            usage={}
        )
        mock_openai_class.return_value = mock_instance

        result = generate_text(
            prompt="测试",
            provider="openai"
        )

        assert result.content == "测试"
        mock_instance.generate_text.assert_called_once()


class TestIntegrationMock:
    """集成测试（使用 Mock）"""

    def test_full_pipeline_mock(self):
        """测试完整流程（mock）"""
        # 1. 创建客户端
        client = OpenAIClient(api_key="test-key")

        # 2. Mock 响应
        doc_content = """
        # 医疗质量评审材料

        ## 一、平均住院日
        本年度平均住院日为 7.2 天，较去年下降 0.5 天。

        ## 二、药占比
        本年度药占比为 28.5%，符合标准要求。

        ## 三、手术量
        本年度手术量为 12500 例，其中三级手术占比 45%。
        """
        mock_message = Mock()
        mock_message.content = doc_content
        mock_choice = Mock()
        mock_choice.message = mock_message
        mock_response = Mock()
        mock_response.choices = [mock_choice]
        mock_response.model = "gpt-4o"
        mock_response.usage = Mock(prompt_tokens=200, completion_tokens=100, total_tokens=300)

        with patch.object(client, "_get_client") as mock_get_client:
            mock_get_client.return_value.chat.completions.create.return_value = mock_response

            # 3. 生成文本
            result = client.generate_text(
                prompt="生成一份医疗质量评审材料，包含平均住院日、药占比、手术量",
                system_prompt="你是一个专业的医疗文档撰写专家",
                model="gpt-4o"
            )

            # 4. 验证结果
            assert "平均住院日" in result.content
            assert "药占比" in result.content
            assert "手术量" in result.content
            assert result.usage["total_tokens"] == 300

    def test_multiple_providers_mock(self):
        """测试多 provider 生成"""
        # OpenAI
        openai_client = OpenAIClient(api_key="openai-key")
        anthropic_client = AnthropicClient(api_key="anthropic-key")

        # OpenAI mock
        mock_openai_message = Mock()
        mock_openai_message.content = "OpenAI 生成"
        mock_openai_choice = Mock()
        mock_openai_choice.message = mock_openai_message
        mock_openai_response = Mock()
        mock_openai_response.choices = [mock_openai_choice]
        mock_openai_response.model = "gpt-4o"
        mock_openai_response.usage = Mock(prompt_tokens=10, completion_tokens=10, total_tokens=20)

        # Anthropic mock
        mock_anthropic_response = Mock()
        mock_anthropic_response.content = [Mock(text="Claude 生成")]
        mock_anthropic_response.model = "claude-3-5-sonnet"
        mock_anthropic_response.usage = Mock(input_tokens=10, output_tokens=10)

        with patch.object(openai_client, "_get_client") as mock_oa:
            mock_oa.return_value.chat.completions.create.return_value = mock_openai_response
            openai_result = openai_client.generate_text("test")

        with patch.object(anthropic_client, "_get_client") as mock_ac:
            mock_ac.return_value.messages.create.return_value = mock_anthropic_response
            anthropic_result = anthropic_client.generate_text("test")

        assert "OpenAI" in openai_result.content
        assert "Claude" in anthropic_result.content
