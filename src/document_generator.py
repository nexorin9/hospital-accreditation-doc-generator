"""文档生成器核心模块 - 从指标数据生成评审文档"""
import logging
from dataclasses import dataclass
from typing import Optional, Callable, Generator, Dict, Any, List

from src.llm_client import LLMClient, create_llm_client, LLMResponse
from src.prompt_builder import render_dimension_prompt, render_prompt

logger = logging.getLogger(__name__)

# 默认支持的数据维度
DEFAULT_DIMENSIONS = [
    "medical_quality",
    "nursing",
    "infection_control",
    "medical_safety",
]

# 默认 chunk 大小（字符数）
DEFAULT_CHUNK_SIZE = 500


@dataclass
class GenerationResult:
    """文档生成结果"""
    content: str
    dimension: str
    model: str
    usage: dict
    chunks: List[str]
    success: bool = True
    error: Optional[str] = None


@dataclass
class MultiDimensionResult:
    """多维度生成结果"""
    results: Dict[str, GenerationResult]
    total_dimensions: int
    successful_dimensions: int
    failed_dimensions: int
    full_document: Optional[str] = None


class DocumentGenerator:
    """文档生成器"""

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        model: str = "gpt-4o",
        provider: str = "openai",
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
    ):
        """
        初始化文档生成器

        Args:
            llm_client: LLM 客户端实例，如果为 None 则自动创建
            model: 使用的模型名称
            provider: LLM provider (openai/anthropic/claude/local)
            chunk_size: 分块大小（用于流式输出）
            progress_callback: 进度回调函数，签名: callback(message, current, total)
        """
        self.llm_client = llm_client or create_llm_client(provider)
        self.model = model
        self.provider = provider
        self.chunk_size = chunk_size
        self.progress_callback = progress_callback

    def _report_progress(self, message: str, current: int, total: int):
        """报告生成进度"""
        if self.progress_callback:
            self.progress_callback(message, current, total)
        else:
            logger.info(f"[{current}/{total}] {message}")

    def generate_single_dimension(
        self,
        dimension: str,
        indicators: List[Dict[str, Any]],
        system_prompt: Optional[str] = None,
    ) -> GenerationResult:
        """
        生成单个维度的评审文档

        Args:
            dimension: 维度名称 (medical_quality/nursing/infection_control/medical_safety)
            indicators: 该维度的指标数据列表
            system_prompt: 可选的系统提示词

        Returns:
            GenerationResult: 包含生成内容和元数据
        """
        self._report_progress(f"开始生成 {dimension} 维度文档", 0, 100)

        # 渲染 prompt
        try:
            prompt = render_dimension_prompt(dimension, indicators)
        except FileNotFoundError as e:
            logger.error(f"模板文件未找到: {e}")
            return GenerationResult(
                content="",
                dimension=dimension,
                model=self.model,
                usage={},
                chunks=[],
                success=False,
                error=f"模板文件未找到: {e}",
            )

        # 设置默认系统提示词
        if not system_prompt:
            system_prompt = (
                "你是一个专业的等级评审材料撰写专家，擅长根据医院指标数据生成 "
                "符合评审格式要求、内容准确、文字规范的评审报告。请确保生成的文档：\n"
                "1. 严格基于提供的指标数据，不得虚构数值\n"
                "2. 使用规范的医学术语和评审用语\n"
                "3. 结构清晰，层次分明\n"
                "4. 对关键数值要明确标注来源"
            )

        self._report_progress(f"调用 LLM 生成 {dimension} 文档...", 30, 100)

        try:
            response = self.llm_client.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                model=self.model,
            )

            # 分块
            chunks = self._split_into_chunks(response.content)

            self._report_progress(f"{dimension} 维度文档生成完成", 100, 100)

            return GenerationResult(
                content=response.content,
                dimension=dimension,
                model=response.model,
                usage=response.usage,
                chunks=chunks,
                success=True,
            )

        except Exception as e:
            logger.error(f"生成 {dimension} 文档时出错: {e}")
            return GenerationResult(
                content="",
                dimension=dimension,
                model=self.model,
                usage={},
                chunks=[],
                success=False,
                error=str(e),
            )

    def generate_multi_dimension(
        self,
        dimensions: List[str],
        indicators: List[Dict[str, Any]],
        system_prompt: Optional[str] = None,
    ) -> MultiDimensionResult:
        """
        生成多个维度的评审文档

        Args:
            dimensions: 维度名称列表
            indicators: 完整指标数据列表（会根据 dimension 字段过滤）
            system_prompt: 可选的系统提示词

        Returns:
            MultiDimensionResult: 包含各维度生成结果和汇总信息
        """
        total = len(dimensions)
        results: Dict[str, GenerationResult] = {}
        successful = 0
        failed = 0

        for idx, dim in enumerate(dimensions, 1):
            self._report_progress(
                f"正在生成第 {idx}/{total} 个维度: {dim}",
                idx - 1,
                total,
            )

            # 过滤该维度的指标
            dim_indicators = [
                ind for ind in indicators if ind.get("dimension") == dim
            ]

            if not dim_indicators:
                logger.warning(f"维度 {dim} 没有对应的指标数据，跳过")
                results[dim] = GenerationResult(
                    content="",
                    dimension=dim,
                    model=self.model,
                    usage={},
                    chunks=[],
                    success=False,
                    error="没有对应的指标数据",
                )
                failed += 1
                continue

            result = self.generate_single_dimension(
                dim, dim_indicators, system_prompt
            )
            results[dim] = result

            if result.success:
                successful += 1
            else:
                failed += 1

        self._report_progress(f"多维度文档生成完成: 成功 {successful}/{total}", total, total)

        return MultiDimensionResult(
            results=results,
            total_dimensions=total,
            successful_dimensions=successful,
            failed_dimensions=failed,
        )

    def generate_full_document(
        self,
        indicators: List[Dict[str, Any]],
        dimensions: Optional[List[str]] = None,
        system_prompt: Optional[str] = None,
    ) -> str:
        """
        生成完整的多维度评审文档

        Args:
            indicators: 完整指标数据列表
            dimensions: 要生成的维度列表，默认为全部
            system_prompt: 可选的系统提示词

        Returns:
            str: 组合后的完整文档
        """
        if dimensions is None:
            dimensions = DEFAULT_DIMENSIONS

        # 先生成各维度文档
        multi_result = self.generate_multi_dimension(
            dimensions, indicators, system_prompt
        )

        # 组合文档
        full_doc_parts = []

        # 添加文档标题
        full_doc_parts.append("# 医院等级评审材料\n")
        full_doc_parts.append("---")

        # 按维度添加内容
        for dim in dimensions:
            result = multi_result.results.get(dim)
            if result and result.success and result.content:
                dim_name = self._get_dimension_display_name(dim)
                full_doc_parts.append(f"\n## {dim_name}\n")
                full_doc_parts.append(result.content)
                full_doc_parts.append("\n---")

        full_document = "\n".join(full_doc_parts)
        multi_result.full_document = full_document

        return full_document

    def generate_streaming(
        self,
        dimension: str,
        indicators: List[Dict[str, Any]],
        system_prompt: Optional[str] = None,
    ) -> Generator[str, None, GenerationResult]:
        """
        流式生成单个维度文档（分块输出）

        Args:
            dimension: 维度名称
            indicators: 指标数据列表
            system_prompt: 可选的系统提示词

        Yields:
            str: 文本块内容

        Returns:
            GenerationResult: 最终生成结果（通过 generator return）
        """
        # 渲染 prompt
        try:
            prompt = render_dimension_prompt(dimension, indicators)
        except FileNotFoundError as e:
            yield f"[错误] 模板文件未找到: {e}"
            return

        if not system_prompt:
            system_prompt = (
                "你是一个专业的等级评审材料撰写专家，擅长根据医院指标数据生成 "
                "符合评审格式要求、内容准确、文字规范的评审报告。"
            )

        self._report_progress(f"开始流式生成 {dimension} 维度文档", 0, 100)

        # 用于累积完整内容
        full_content = []
        result_usage = {}

        try:
            # 获取流式响应
            streaming_response = self.llm_client.generate_streaming(
                prompt=prompt,
                system_prompt=system_prompt,
                model=self.model,
            )

            current_chunk = []

            for chunk_text in streaming_response:
                current_chunk.append(chunk_text)
                full_content.append(chunk_text)

                # 当累积到一定长度时分块输出
                if sum(len(c) for c in current_chunk) >= self.chunk_size:
                    chunk_content = "".join(current_chunk)
                    yield chunk_content
                    current_chunk = []

            # 输出剩余内容
            if current_chunk:
                yield "".join(current_chunk)

            final_content = "".join(full_content)
            chunks = self._split_into_chunks(final_content)

            # 尝试获取 usage 信息（如果客户端支持）
            if hasattr(self.llm_client, "last_response") and self.llm_client.last_response:
                resp = self.llm_client.last_response
                result_usage = resp.usage if hasattr(resp, "usage") else {}

            self._report_progress(f"{dimension} 维度流式生成完成", 100, 100)

            yield from []  # 确保 generator 结束

        except Exception as e:
            logger.error(f"流式生成 {dimension} 文档时出错: {e}")
            yield f"[错误] 生成失败: {e}"

        return GenerationResult(
            content="".join(full_content),
            dimension=dimension,
            model=self.model,
            usage=result_usage,
            chunks=[],
            success=True,
        )

    def generate_multi_dimension_streaming(
        self,
        dimensions: List[str],
        indicators: List[Dict[str, Any]],
        system_prompt: Optional[str] = None,
    ) -> Generator[tuple, None, MultiDimensionResult]:
        """
        流式生成多维度文档

        Args:
            dimensions: 维度名称列表
            indicators: 完整指标数据列表
            system_prompt: 可选的系统提示词

        Yields:
            tuple: (dimension, chunk_text) 分块内容
        """
        total = len(dimensions)
        results: Dict[str, GenerationResult] = {}
        successful = 0
        failed = 0

        for idx, dim in enumerate(dimensions, 1):
            self._report_progress(
                f"流式生成第 {idx}/{total} 个维度: {dim}",
                idx - 1,
                total,
            )

            # 过滤该维度的指标
            dim_indicators = [
                ind for ind in indicators if ind.get("dimension") == dim
            ]

            if not dim_indicators:
                logger.warning(f"维度 {dim} 没有对应的指标数据，跳过")
                results[dim] = GenerationResult(
                    content="",
                    dimension=dim,
                    model=self.model,
                    usage={},
                    chunks=[],
                    success=False,
                    error="没有对应的指标数据",
                )
                failed += 1
                continue

            # 使用普通生成（简化处理）
            result = self.generate_single_dimension(dim, dim_indicators, system_prompt)
            results[dim] = result

            if result.success:
                successful += 1
                # 流式输出各块
                for chunk in result.chunks:
                    yield (dim, chunk)
            else:
                failed += 1

        self._report_progress(
            f"多维度流式文档生成完成: 成功 {successful}/{total}",
            total,
            total,
        )

    def _split_into_chunks(self, text: str, chunk_size: Optional[int] = None) -> List[str]:
        """
        将文本分割成块

        Args:
            text: 要分割的文本
            chunk_size: 块大小，默认为 self.chunk_size

        Returns:
            List[str]: 文本块列表
        """
        if chunk_size is None:
            chunk_size = self.chunk_size

        if not text:
            return []

        # 按段落分割，保持段落完整性
        paragraphs = text.split("\n")
        chunks = []
        current_chunk = []
        current_size = 0

        for para in paragraphs:
            para_size = len(para)

            if current_size + para_size > chunk_size and current_chunk:
                chunks.append("\n".join(current_chunk))
                current_chunk = []
                current_size = 0

            current_chunk.append(para)
            current_size += para_size + 1  # +1 for newline

        if current_chunk:
            chunks.append("\n".join(current_chunk))

        return chunks

    def _get_dimension_display_name(self, dimension: str) -> str:
        """获取维度的中文显示名称"""
        names = {
            "medical_quality": "医疗质量",
            "nursing": "护理管理",
            "infection_control": "院感控制",
            "medical_safety": "医疗安全管理",
        }
        return names.get(dimension, dimension)


def generate_single_dimension(
    dimension: str,
    indicators: List[Dict[str, Any]],
    model: str = "gpt-4o",
    provider: str = "openai",
) -> GenerationResult:
    """
    便捷函数：生成单个维度文档

    Args:
        dimension: 维度名称
        indicators: 指标数据列表
        model: 模型名称
        provider: LLM provider

    Returns:
        GenerationResult: 生成结果
    """
    generator = DocumentGenerator(model=model, provider=provider)
    return generator.generate_single_dimension(dimension, indicators)


def generate_full_document(
    indicators: List[Dict[str, Any]],
    dimensions: Optional[List[str]] = None,
    model: str = "gpt-4o",
    provider: str = "openai",
) -> str:
    """
    便捷函数：生成完整评审文档

    Args:
        indicators: 指标数据列表
        dimensions: 维度列表
        model: 模型名称
        provider: LLM provider

    Returns:
        str: 完整文档内容
    """
    generator = DocumentGenerator(model=model, provider=provider)
    return generator.generate_full_document(indicators, dimensions)
