"""流式生成（SSE）支持模块 - 等级评审材料生成与校验系统"""
import json
import logging
from typing import Optional, Generator, Dict, Any, Callable

from src.llm_client import create_llm_client, LLMClient

logger = logging.getLogger(__name__)


class StreamingError(Exception):
    """流式生成错误"""
    pass


def generate_streaming_sse(
    prompt: str,
    model: str = "gpt-4o",
    provider: str = "openai",
    system_prompt: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> Generator[str, None, None]:
    """
    生成流式 SSE 响应的 Generator

    Args:
        prompt: 用户输入的 prompt
        model: LLM 模型名称
        provider: LLM provider (openai/anthropic/local)
        system_prompt: 系统提示词
        api_key: API 密钥（可选）
        base_url: API base URL（可选）

    Yields:
        SSE 格式的数据字符串
    """
    try:
        # 创建 LLM 客户端
        llm_client = create_llm_client(provider, api_key, base_url)

        # 发送开始事件
        yield "event: start\ndata: {\"status\": \"started\"}\n\n"

        # 流式生成
        full_content = ""
        chunk_count = 0

        for chunk in llm_client.generate_streaming(prompt, system_prompt, model):
            full_content += chunk
            chunk_count += 1

            # 发送数据块事件
            data = {
                "type": "chunk",
                "content": chunk,
                "full_content": full_content,
                "chunk_index": chunk_count,
            }
            yield f"event: chunk\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

        # 发送完成事件
        data = {
            "status": "completed",
            "full_content": full_content,
            "total_chunks": chunk_count,
        }
        yield f"event: done\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    except Exception as e:
        logger.error(f"流式生成出错: {e}", exc_info=True)
        error_data = {
            "status": "error",
            "error": str(e),
            "error_type": type(e).__name__,
        }
        yield f"event: error\ndata: {json.dumps(error_data, ensure_ascii=False)}\n\n"


def generate_mock_streaming_sse(
    prompt: str,
    model: str = "mock",
    provider: str = "mock",
    system_prompt: Optional[str] = None,
) -> Generator[str, None, None]:
    """
    生成模拟的流式 SSE 响应（当没有真实 API key 时使用）

    Args:
        prompt: 用户输入的 prompt
        model: 模型名称（忽略）
        provider: provider（忽略）
        system_prompt: 系统提示词

    Yields:
        SSE 格式的数据字符串
    """
    # 模拟文档内容
    mock_content = """# 医院等级评审材料

## 医疗质量

**平均住院日**：7.2天（2024年）
- 目标值：≤8天
- 同比下降：0.3天

**药占比**：28.5%（2024年）
- 目标值：≤30%
- 同比下降：1.2%

**手术量**：12,850例（2024年）
- 同比增长：8.3%

**死亡率**：0.42%（2024年）
- 目标值：≤0.5%

---

## 护理管理

**床护比**：1:0.61（2024年）
- 目标值：≥1:0.6

**导尿管相关感染率**：0.8‰（2024年）
- 目标值：≤1‰

**压疮发生率**：0.15%（2024年）
- 目标值：≤0.2%

---

*注：此为模拟文档，实际使用请配置真实的 API key*
"""

    # 模拟逐字输出
    import time
    words = mock_content.split('\n')
    full_content = ""

    yield "event: start\ndata: {\"status\": \"started\"}\n\n"

    for line in words:
        for char in line:
            full_content += char
            data = {
                "type": "chunk",
                "content": char,
                "full_content": full_content,
            }
            yield f"event: chunk\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
            time.sleep(0.01)  # 模拟打字效果

        full_content += '\n'
        newline_data = {"type": "chunk", "content": "\n", "full_content": full_content}
        yield f"event: chunk\ndata: {json.dumps(newline_data, ensure_ascii=False)}\n\n"

    data = {
        "status": "completed",
        "full_content": full_content,
        "total_chunks": len(full_content),
        "mock": True,
    }
    yield f"event: done\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def stream_to_flask_response(
    prompt: str,
    model: str = "gpt-4o",
    provider: str = "openai",
    system_prompt: Optional[str] = None,
    use_mock: bool = False,
) -> Generator[str, None, None]:
    """
    将流式输出转换为 Flask Response

    用于 Flask 应用中的流式路由

    Args:
        prompt: 用户 prompt
        model: 模型名称
        provider: LLM provider
        system_prompt: 系统提示词
        use_mock: 是否使用模拟模式

    Yields:
        符合 SSE 格式的字符串
    """
    # 生成器函数
    if use_mock:
        generator = generate_mock_streaming_sse(prompt, model, provider, system_prompt)
    else:
        generator = generate_streaming_sse(prompt, model, provider, system_prompt)

    try:
        for chunk in generator:
            yield chunk
    except GeneratorExit:
        logger.info("客户端断开连接，停止流式生成")
    except Exception as e:
        logger.error(f"流式生成错误: {e}", exc_info=True)
        error_data = json.dumps({
            "status": "error",
            "error": str(e),
        }, ensure_ascii=False)
        yield f"event: error\ndata: {error_data}\n\n"


def parse_sse_event(line: str) -> tuple:
    """
    解析 SSE 事件行

    Args:
        line: SSE 事件行

    Returns:
        (event_type, data) 元组
    """
    if line.startswith("event:"):
        return (line[6:].strip(), None)
    elif line.startswith("data:"):
        return (None, line[5:].strip())
    return (None, None)


def format_sse_event(event_type: str, data: Dict[str, Any]) -> str:
    """
    格式化 SSE 事件

    Args:
        event_type: 事件类型
        data: 事件数据

    Returns:
        SSE 格式字符串
    """
    return f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
