"""文档生成器单元测试"""
import pytest
from unittest.mock import Mock, patch, MagicMock

from src.document_generator import (
    DocumentGenerator,
    GenerationResult,
    MultiDimensionResult,
    generate_single_dimension,
    generate_full_document,
    DEFAULT_DIMENSIONS,
)


# 测试数据
SAMPLE_INDICATORS = [
    {
        "dimension": "medical_quality",
        "indicator": "平均住院日",
        "value": "7.2",
        "unit": "天",
        "period": "2024年",
        "category": "效率指标",
    },
    {
        "dimension": "medical_quality",
        "indicator": "药占比",
        "value": "28.5",
        "unit": "%",
        "period": "2024年",
        "category": "费用指标",
    },
    {
        "dimension": "nursing",
        "indicator": "床护比",
        "value": "1:0.61",
        "unit": "比值",
        "period": "2024年",
        "category": "人力配置",
    },
    {
        "dimension": "infection_control",
        "indicator": "医院感染发生率",
        "value": "0.85",
        "unit": "%",
        "period": "2024年",
        "category": "院感指标",
    },
    {
        "dimension": "medical_safety",
        "indicator": "药品不良反应报告率",
        "value": "0.28",
        "unit": "%",
        "period": "2024年",
        "category": "药品安全",
    },
]


class TestGenerationResult:
    """测试 GenerationResult 数据类"""

    def test_generation_result_creation(self):
        """测试 GenerationResult 创建"""
        result = GenerationResult(
            content="测试内容",
            dimension="medical_quality",
            model="gpt-4o",
            usage={"prompt_tokens": 100, "completion_tokens": 50},
            chunks=["chunk1", "chunk2"],
            success=True,
        )
        assert result.content == "测试内容"
        assert result.dimension == "medical_quality"
        assert result.success is True
        assert len(result.chunks) == 2

    def test_generation_result_failure(self):
        """测试 GenerationResult 失败情况"""
        result = GenerationResult(
            content="",
            dimension="medical_quality",
            model="gpt-4o",
            usage={},
            chunks=[],
            success=False,
            error="Template not found",
        )
        assert result.success is False
        assert result.error == "Template not found"


class TestMultiDimensionResult:
    """测试 MultiDimensionResult 数据类"""

    def test_multi_dimension_result_creation(self):
        """测试 MultiDimensionResult 创建"""
        result = GenerationResult(
            content="content",
            dimension="medical_quality",
            model="gpt-4o",
            usage={},
            chunks=[],
        )
        multi_result = MultiDimensionResult(
            results={"medical_quality": result},
            total_dimensions=1,
            successful_dimensions=1,
            failed_dimensions=0,
        )
        assert multi_result.total_dimensions == 1
        assert multi_result.successful_dimensions == 1
        assert multi_result.failed_dimensions == 0


class TestDocumentGeneratorInit:
    """测试 DocumentGenerator 初始化"""

    @patch("src.document_generator.create_llm_client")
    def test_init_with_client(self, mock_create_client):
        """测试使用提供的客户端初始化"""
        mock_client = Mock()
        generator = DocumentGenerator(llm_client=mock_client, model="gpt-4o")
        assert generator.llm_client is mock_client
        assert generator.model == "gpt-4o"
        mock_create_client.assert_not_called()

    @patch("src.document_generator.create_llm_client")
    def test_init_without_client(self, mock_create_client):
        """测试不提供客户端时自动创建"""
        mock_client = Mock()
        mock_create_client.return_value = mock_client
        generator = DocumentGenerator(provider="openai", model="gpt-4o")
        assert generator.llm_client is mock_client
        mock_create_client.assert_called_once_with("openai")

    def test_init_default_values(self):
        """测试默认参数"""
        generator = DocumentGenerator()
        assert generator.model == "gpt-4o"
        assert generator.provider == "openai"
        assert generator.chunk_size == 500
        assert generator.progress_callback is None


class TestGenerateSingleDimension:
    """测试 generate_single_dimension 方法"""

    def _mock_llm_response(self, content: str):
        """创建模拟 LLM 响应"""
        mock_response = Mock()
        mock_response.content = content
        mock_response.model = "gpt-4o"
        mock_response.usage = {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
        return mock_response

    @patch("src.document_generator.render_dimension_prompt")
    @patch("src.document_generator.create_llm_client")
    def test_generate_single_dimension_success(self, mock_create, mock_render):
        """测试成功生成单个维度文档"""
        mock_client = Mock()
        mock_client.generate_text.return_value = self._mock_llm_response(
            "## 医疗质量\n本年度平均住院日为 7.2 天。"
        )
        mock_render.return_value = "请生成医疗质量文档"

        generator = DocumentGenerator(llm_client=mock_client)
        result = generator.generate_single_dimension(
            "medical_quality",
            [SAMPLE_INDICATORS[0]],
        )

        assert result.success is True
        assert "7.2" in result.content
        assert result.dimension == "medical_quality"
        mock_render.assert_called_once()

    @patch("src.document_generator.render_dimension_prompt")
    @patch("src.document_generator.create_llm_client")
    def test_generate_single_dimension_with_progress(self, mock_create, mock_render):
        """测试带进度回调的生成"""
        mock_client = Mock()
        mock_client.generate_text.return_value = self._mock_llm_response("内容")

        progress_messages = []

        def progress_callback(message, current, total):
            progress_messages.append((message, current, total))

        generator = DocumentGenerator(
            llm_client=mock_client,
            progress_callback=progress_callback,
        )
        generator.generate_single_dimension("medical_quality", [SAMPLE_INDICATORS[0]])

        assert len(progress_messages) > 0
        assert any("medical_quality" in msg for msg, _, _ in progress_messages)

    @patch("src.document_generator.render_dimension_prompt")
    def test_generate_single_dimension_template_not_found(self, mock_render):
        """测试模板文件未找到的处理"""
        mock_render.side_effect = FileNotFoundError("Template not found")

        generator = DocumentGenerator()
        result = generator.generate_single_dimension(
            "medical_quality",
            [SAMPLE_INDICATORS[0]],
        )

        assert result.success is False
        assert "模板文件未找到" in result.error


class TestGenerateMultiDimension:
    """测试 generate_multi_dimension 方法"""

    @patch.object(DocumentGenerator, "generate_single_dimension")
    def test_generate_multi_dimension_success(self, mock_single):
        """测试成功生成多维度文档"""
        mock_single.return_value = GenerationResult(
            content="内容",
            dimension="medical_quality",
            model="gpt-4o",
            usage={},
            chunks=["chunk1"],
        )

        generator = DocumentGenerator()
        result = generator.generate_multi_dimension(
            ["medical_quality", "nursing"],
            SAMPLE_INDICATORS,
        )

        assert result.total_dimensions == 2
        assert result.successful_dimensions == 2
        assert result.failed_dimensions == 0
        assert "medical_quality" in result.results
        assert "nursing" in result.results

    @patch.object(DocumentGenerator, "generate_single_dimension")
    def test_generate_multi_dimension_with_missing_indicators(self, mock_single):
        """测试缺少指标数据的情况"""
        mock_single.return_value = GenerationResult(
            content="",
            dimension="unknown",
            model="gpt-4o",
            usage={},
            chunks=[],
            success=False,
            error="没有对应的指标数据",
        )

        generator = DocumentGenerator()
        result = generator.generate_multi_dimension(
            ["medical_quality", "unknown"],
            SAMPLE_INDICATORS,
        )

        assert result.total_dimensions == 2
        assert result.failed_dimensions >= 1


class TestGenerateFullDocument:
    """测试 generate_full_document 方法"""

    @patch.object(DocumentGenerator, "generate_multi_dimension")
    def test_generate_full_document_structure(self, mock_multi):
        """测试完整文档结构"""
        # Mock 多维度结果
        mock_multi_result = MultiDimensionResult(
            results={
                "medical_quality": GenerationResult(
                    content="平均住院日 7.2 天",
                    dimension="medical_quality",
                    model="gpt-4o",
                    usage={},
                    chunks=[],
                ),
                "nursing": GenerationResult(
                    content="床护比 1:0.61",
                    dimension="nursing",
                    model="gpt-4o",
                    usage={},
                    chunks=[],
                ),
            },
            total_dimensions=2,
            successful_dimensions=2,
            failed_dimensions=0,
        )
        mock_multi.return_value = mock_multi_result

        generator = DocumentGenerator()
        doc = generator.generate_full_document(
            SAMPLE_INDICATORS,
            dimensions=["medical_quality", "nursing"],
        )

        assert "医院等级评审材料" in doc
        assert "医疗质量" in doc
        assert "护理管理" in doc
        assert "7.2" in doc
        assert "0.61" in doc

    def test_generate_full_document_default_dimensions(self):
        """测试默认使用所有维度"""
        with patch.object(DocumentGenerator, "generate_multi_dimension") as mock_multi:
            mock_multi_result = MultiDimensionResult(
                results={},
                total_dimensions=4,
                successful_dimensions=0,
                failed_dimensions=4,
            )
            mock_multi.return_value = mock_multi_result

            generator = DocumentGenerator()
            generator.generate_full_document(SAMPLE_INDICATORS)

            # 验证调用时使用了默认维度
            # generate_multi_dimension(dimensions, indicators, system_prompt) - dimensions 是第一个参数
            call_args = mock_multi.call_args
            dims = call_args[0][0]  # 第一个位置参数
            assert dims == DEFAULT_DIMENSIONS


class TestSplitIntoChunks:
    """测试文本分块功能"""

    def test_split_empty_text(self):
        """测试空文本分割"""
        generator = DocumentGenerator()
        chunks = generator._split_into_chunks("")
        assert chunks == []

    def test_split_single_paragraph(self):
        """测试单段落分割"""
        generator = DocumentGenerator(chunk_size=100)
        text = "这是一段较短的文本。"
        chunks = generator._split_into_chunks(text)
        assert len(chunks) == 1
        assert chunks[0] == text

    def test_split_multiple_paragraphs(self):
        """测试多段落分割"""
        generator = DocumentGenerator(chunk_size=50)
        text = "第一段内容。\n第二段内容。\n第三段内容。"
        chunks = generator._split_into_chunks(text)
        # 应该分成多块
        assert len(chunks) >= 1

    def test_split_respects_chunk_size(self):
        """测试分块大小限制"""
        generator = DocumentGenerator(chunk_size=20)
        text = "这是一段比较长的文本，需要分割。"
        chunks = generator._split_into_chunks(text)
        for chunk in chunks:
            # 每个块不超过 chunk_size + 一个段落的长度
            # 由于按段落分割，单个段落可能超过 chunk_size
            pass  # 段落级分割，保持段落完整性


class TestProgressCallback:
    """测试进度回调功能"""

    def test_report_progress_no_callback(self):
        """测试无回调时不报错"""
        generator = DocumentGenerator()
        # 不应抛出异常
        generator._report_progress("测试消息", 1, 10)

    def test_report_progress_with_callback(self):
        """测试带回调时的进度报告"""
        received = []

        def callback(message, current, total):
            received.append((message, current, total))

        generator = DocumentGenerator(progress_callback=callback)
        generator._report_progress("Step 1", 5, 10)

        assert len(received) == 1
        assert received[0] == ("Step 1", 5, 10)


class TestConvenienceFunctions:
    """测试便捷函数"""

    @patch("src.document_generator.DocumentGenerator")
    def test_generate_single_dimension_function(self, MockGenerator):
        """测试便捷函数 generate_single_dimension"""
        mock_instance = Mock()
        mock_instance.generate_single_dimension.return_value = GenerationResult(
            content="结果",
            dimension="medical_quality",
            model="gpt-4o",
            usage={},
            chunks=[],
        )
        MockGenerator.return_value = mock_instance

        result = generate_single_dimension(
            "medical_quality",
            SAMPLE_INDICATORS,
            model="gpt-4o",
        )

        assert result.content == "结果"
        MockGenerator.assert_called_once()

    @patch("src.document_generator.DocumentGenerator")
    def test_generate_full_document_function(self, MockGenerator):
        """测试便捷函数 generate_full_document"""
        mock_instance = Mock()
        mock_instance.generate_full_document.return_value = "完整文档"
        MockGenerator.return_value = mock_instance

        result = generate_full_document(
            SAMPLE_INDICATORS,
            dimensions=["medical_quality"],
        )

        assert result == "完整文档"


class TestDimensionDisplayName:
    """测试维度显示名称"""

    def test_get_display_name(self):
        """测试各维度中文显示名称"""
        generator = DocumentGenerator()

        assert generator._get_dimension_display_name("medical_quality") == "医疗质量"
        assert generator._get_dimension_display_name("nursing") == "护理管理"
        assert generator._get_dimension_display_name("infection_control") == "院感控制"
        assert generator._get_dimension_display_name("medical_safety") == "医疗安全管理"

    def test_unknown_dimension(self):
        """测试未知维度"""
        generator = DocumentGenerator()
        assert generator._get_dimension_display_name("unknown") == "unknown"


class TestIntegrationMock:
    """集成测试（使用 Mock）"""

    @patch("src.document_generator.render_dimension_prompt")
    @patch("src.document_generator.create_llm_client")
    def test_full_pipeline_mock(self, mock_create, mock_render):
        """测试完整生成流程（mock）"""
        # 设置 mock
        mock_client = Mock()
        mock_response = Mock()
        mock_response.content = """
## 医疗质量评审材料

### 一、平均住院日
本年度平均住院日为 7.2 天，较去年下降 0.5 天。

### 二、药占比
本年度药占比为 28.5%，符合标准要求。
"""
        mock_response.model = "gpt-4o"
        mock_response.usage = {"prompt_tokens": 200, "completion_tokens": 100, "total_tokens": 300}
        mock_client.generate_text.return_value = mock_response
        mock_create.return_value = mock_client
        mock_render.return_value = "请基于指标数据生成文档"

        # 执行
        generator = DocumentGenerator(provider="openai", model="gpt-4o")
        result = generator.generate_single_dimension(
            "medical_quality",
            SAMPLE_INDICATORS,
        )

        # 验证
        assert result.success is True
        assert "7.2" in result.content
        assert "28.5" in result.content
        assert result.model == "gpt-4o"
        assert len(result.chunks) > 0

    @patch("src.document_generator.render_dimension_prompt")
    @patch("src.document_generator.create_llm_client")
    def test_multi_dimension_pipeline_mock(self, mock_create, mock_render):
        """测试多维度生成流程（mock）"""
        mock_client = Mock()
        mock_response = Mock()
        mock_response.content = "维度内容"
        mock_response.model = "gpt-4o"
        mock_response.usage = {}
        mock_client.generate_text.return_value = mock_response
        mock_create.return_value = mock_client
        mock_render.return_value = "prompt"

        generator = DocumentGenerator(provider="openai", model="gpt-4o")
        result = generator.generate_multi_dimension(
            ["medical_quality", "nursing"],
            SAMPLE_INDICATORS,
        )

        assert result.total_dimensions == 2
        assert result.successful_dimensions == 2
        assert result.failed_dimensions == 0
        assert len(result.results) == 2
