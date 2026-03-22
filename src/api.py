"""FastAPI Web API - 等级评审材料生成与校验系统 REST API"""
import json
import time
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from src.document_generator import DocumentGenerator, GenerationResult
from src.verification_engine import verify_document, VerificationResult
from src.report_generator import generate_report, generate_html_report, generate_json_report
from src.data_loader import load_csv, load_excel, normalize_dataframe, detect_column_types
from src.llm_client import create_llm_client
from src.streaming import generate_streaming_sse, generate_mock_streaming_sse
from src.prompt_builder import render_prompt
from src.task_queue import submit_task, get_task_status, get_task_info, cancel_task, list_tasks, TaskStatus
from src.audit import audit_log
import pandas as pd

logger = logging.getLogger(__name__)

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent

# 内存限流计数器
rate_limit_storage: Dict[str, List[float]] = {}


# ============== Pydantic Models ==============

class IndicatorItem(BaseModel):
    """指标数据项"""
    dimension: str = Field(default="medical_quality", description="维度名称")
    indicator: str = Field(..., description="指标名称")
    value: Any = Field(..., description="指标数值")
    unit: str = Field(default="", description="单位")
    period: str = Field(default="2024年", description="统计周期")
    category: str = Field(default="", description="类别")


class GenerateRequest(BaseModel):
    """生成文档请求"""
    indicators: Optional[List[IndicatorItem]] = Field(default=None, description="指标数据列表")
    indicators_json: Optional[str] = Field(default=None, description="指标数据 JSON 字符串")
    dimensions: str = Field(default="all", description="维度列表，逗号分隔或 'all'")
    model: str = Field(default="gpt-4o", description="LLM 模型")
    provider: str = Field(default="openai", description="LLM provider")
    indicators_medical_quality: Optional[str] = Field(default=None, description="医疗质量维度指标 JSON")
    indicators_nursing: Optional[str] = Field(default=None, description="护理管理维度指标 JSON")
    indicators_infection_control: Optional[str] = Field(default=None, description="院感控制维度指标 JSON")
    indicators_medical_safety: Optional[str] = Field(default=None, description="医疗安全管理维度指标 JSON")


class GenerateResponse(BaseModel):
    """生成文档响应"""
    success: bool
    mock: bool = False
    message: str = ""
    document: str
    dimensions: List[str]


class VerifyRequest(BaseModel):
    """校验文档请求"""
    document: str = Field(..., description="要校验的文档文本")
    indicators: Optional[List[IndicatorItem]] = Field(default=None, description="指标数据列表")
    indicators_json: Optional[str] = Field(default=None, description="指标数据 JSON 字符串")
    tolerance: float = Field(default=0.01, description="容差，默认 1%")


class VerificationResultItem(BaseModel):
    """校验结果项"""
    indicator_name: str
    text_value: float
    source_value: float
    deviation_rate: float
    is_consistent: bool
    text_excerpt: str
    indicator_type: str


class VerifySummary(BaseModel):
    """校验摘要"""
    total: int
    consistent: int
    inconsistent: int
    consistency_rate: float


class VerifyResponse(BaseModel):
    """校验文档响应"""
    success: bool
    summary: VerifySummary
    text_report: str
    html_report: str
    json_report: Dict[str, Any]


class PipelineRequest(BaseModel):
    """完整流程请求"""
    indicators: Optional[List[IndicatorItem]] = Field(default=None, description="指标数据列表")
    indicators_json: Optional[str] = Field(default=None, description="指标数据 JSON 字符串")
    dimensions: str = Field(default="all", description="维度列表")
    model: str = Field(default="gpt-4o", description="LLM 模型")
    provider: str = Field(default="openai", description="LLM provider")


class PipelineResponse(BaseModel):
    """完整流程响应"""
    success: bool
    mock: bool = False
    message: str = ""
    document: str
    verification_html: str
    summary: VerifySummary


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str
    service: str
    version: str


# ============== Rate Limiting Middleware ==============

async def rate_limit_middleware(request: Request, call_next, requests_per_minute: int = 60):
    """基于内存的限流中间件"""
    client_ip = request.client.host if request.client else "unknown"
    current_time = time.time()
    minute_ago = current_time - 60

    # 获取该 IP 的请求历史
    if client_ip not in rate_limit_storage:
        rate_limit_storage[client_ip] = []

    # 清理超过1分钟的请求记录
    rate_limit_storage[client_ip] = [
        t for t in rate_limit_storage[client_ip] if t > minute_ago
    ]

    # 检查是否超过限制
    if len(rate_limit_storage[client_ip]) >= requests_per_minute:
        return JSONResponse(
            status_code=429,
            content={
                "error": "请求过于频繁，请稍后再试",
                "retry_after_seconds": 60
            }
        )

    # 记录本次请求
    rate_limit_storage[client_ip].append(current_time)

    response = await call_next(request)
    return response


# ============== Helper Functions ==============

def parse_indicators_api(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """解析指标数据，支持多种格式"""
    indicators = []

    # 情况1：indicators 字段（直接是列表）
    if "indicators" in data and data["indicators"]:
        indicators.extend(data["indicators"])

    # 情况2：JSON 字符串
    if not indicators and data.get("indicators_json"):
        import json
        try:
            ind_data = json.loads(data["indicators_json"])
            if isinstance(ind_data, list):
                indicators.extend(ind_data)
        except (json.JSONDecodeError, TypeError):
            pass

    # 情况3：分别指定维度
    if not indicators:
        import json
        for dim in ["medical_quality", "nursing", "infection_control", "medical_safety"]:
            dim_key = f"indicators_{dim}"
            if data.get(dim_key):
                try:
                    dim_inds = json.loads(data[dim_key]) if isinstance(data[dim_key], str) else data[dim_key]
                    if isinstance(dim_inds, list):
                        for ind in dim_inds:
                            ind["dimension"] = dim
                            indicators.append(ind)
                except (json.JSONDecodeError, TypeError):
                    pass

    # 标准化指标格式
    normalized = []
    for ind in indicators:
        if isinstance(ind, dict):
            normalized_ind = {
                "dimension": ind.get("dimension", "medical_quality"),
                "indicator": ind.get("indicator") or ind.get("name") or ind.get("指标名称", ""),
                "value": ind.get("value") or ind.get("数值") or ind.get("value", 0),
                "unit": ind.get("unit") or ind.get("单位") or ind.get("unit", ""),
                "period": ind.get("period") or ind.get("周期") or ind.get("period", "2024年"),
                "category": ind.get("category") or ind.get("类别") or ind.get("category", ""),
            }
            if normalized_ind["indicator"]:
                normalized.append(normalized_ind)

    return normalized


def dataframe_to_indicators_api(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """将 DataFrame 转换为指标列表格式"""
    indicators = []
    types = detect_column_types(df)

    name_col = None
    value_col = None
    dimension_col = None
    unit_col = None
    period_col = None
    category_col = None

    for col in df.columns:
        col_lower = col.lower()
        if "名称" in col or "name" in col_lower or "指标" in col:
            name_col = col
        elif "值" in col or "value" in col_lower or "数值" in col:
            value_col = col
        elif "维度" in col or "dimension" in col_lower:
            dimension_col = col
        elif "单位" in col or "unit" in col_lower:
            unit_col = col
        elif "周期" in col or "period" in col_lower or "时间" in col:
            period_col = col
        elif "类别" in col or "category" in col_lower or "分类" in col:
            category_col = col

    if name_col is None:
        text_cols = types.get("text", [])
        if text_cols:
            name_col = text_cols[0]

    if value_col is None:
        numeric_cols = types.get("numeric", [])
        if len(numeric_cols) > 1:
            value_col = numeric_cols[1]
        elif numeric_cols:
            value_col = numeric_cols[0]

    for _, row in df.iterrows():
        ind = {}

        if name_col and name_col in row:
            ind["indicator"] = str(row[name_col])
        elif name_col is None:
            if df.columns[0] in row:
                ind["indicator"] = str(row[df.columns[0]])

        if value_col and value_col in row:
            ind["value"] = row[value_col]
        elif value_col is None:
            for col in types.get("numeric", []):
                if col in row:
                    try:
                        ind["value"] = float(row[col])
                        break
                    except (ValueError, TypeError):
                        continue

        if dimension_col and dimension_col in row:
            ind["dimension"] = str(row[dimension_col])
        else:
            ind["dimension"] = "medical_quality"

        if unit_col and unit_col in row:
            ind["unit"] = str(row[unit_col])

        if period_col and period_col in row:
            ind["period"] = str(row[period_col])
        else:
            ind["period"] = "2024年"

        if category_col and category_col in row:
            ind["category"] = str(row[category_col])

        if "indicator" in ind and "value" in ind:
            indicators.append(ind)

    return indicators


def generate_mock_document(indicators: List[Dict[str, Any]], dimensions: List[str]) -> str:
    """生成模拟文档（当没有真实 API key 时使用）"""
    dim_names = {
        "medical_quality": "医疗质量",
        "nursing": "护理管理",
        "infection_control": "院感控制",
        "medical_safety": "医疗安全管理",
    }

    parts = ["# 医院等级评审材料\n", "---"]

    for dim in dimensions:
        dim_indicators = [i for i in indicators if i.get("dimension") == dim]
        if not dim_indicators:
            dim_indicators = indicators

        parts.append(f"\n## {dim_names.get(dim, dim)}\n")

        for ind in dim_indicators[:5]:
            name = ind.get("indicator", "未知指标")
            value = ind.get("value", "N/A")
            unit = ind.get("unit", "")
            period = ind.get("period", "2024年")
            parts.append(f"**{name}**：{value}{unit}（{period}）\n")

        parts.append("\n---\n")

    parts.append("\n*注：此为模拟文档，实际使用请配置真实的 API key*")
    return "".join(parts)


# ============== FastAPI App ==============

def create_api_app() -> FastAPI:
    """创建并配置 FastAPI 应用"""
    app = FastAPI(
        title="医院等级评审材料生成 API",
        description="等级评审材料自动生成与校验系统的 REST API 接口",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # 配置 CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 注册路由
    register_routes(app)

    return app


def register_routes(app: FastAPI):
    """注册所有 API 路由"""

    @app.get("/api/health", response_model=HealthResponse, tags=["系统"])
    async def health_check():
        """健康检查"""
        return HealthResponse(
            status="ok",
            service="hospital-accreditation-api",
            version="1.0.0"
        )

    @app.post("/api/generate", response_model=GenerateResponse, tags=["文档生成"])
    async def generate_document(request: GenerateRequest):
        """生成评审文档"""
        start_time = time.time()
        client_ip = "unknown"

        try:
            # 解析指标数据
            data = request.model_dump(exclude_none=True)
            indicators = parse_indicators_api(data)

            if not indicators:
                duration = time.time() - start_time
                audit_log(
                    action="generate_document",
                    input_summary=f"dimensions={request.dimensions}, provider={request.provider}",
                    output_summary="",
                    duration=duration,
                    status="failure",
                    error_message="No valid indicator data",
                    ip_address=client_ip,
                )
                raise HTTPException(status_code=400, detail="没有找到有效的指标数据")

            # 解析维度
            dimensions_str = request.dimensions
            if dimensions_str == "all":
                dimensions_list = ["medical_quality", "nursing", "infection_control", "medical_safety"]
            else:
                dimensions_list = [d.strip() for d in dimensions_str.split(",")]

            # 尝试使用真实 LLM
            use_mock = False
            mock_message = ""
            try:
                llm_client = create_llm_client(request.provider)
                generator = DocumentGenerator(llm_client=llm_client, model=request.model, provider=request.provider)
                document = generator.generate_full_document(
                    indicators=indicators,
                    dimensions=dimensions_list,
                )
                if not document or len(document.strip()) < 50:
                    logger.warning("文档内容过短，可能生成失败，使用模拟文档")
                    document = generate_mock_document(indicators, dimensions_list)
                    use_mock = True
                    mock_message = "模拟模式：LLM 未返回有效内容"
            except Exception as e:
                logger.warning(f"LLM API 调用失败，使用模拟模式: {e}")
                document = generate_mock_document(indicators, dimensions_list)
                use_mock = True
                mock_message = f"模拟模式：{str(e)}"

            duration = time.time() - start_time
            audit_log(
                action="generate_document",
                input_summary=f"indicators={len(indicators)}, dimensions={','.join(dimensions_list)}, model={request.model}, provider={request.provider}",
                output_summary=f"document length={len(document)} chars, mock={use_mock}",
                duration=duration,
                status="success",
                ip_address=client_ip,
            )

            return GenerateResponse(
                success=True,
                mock=use_mock,
                message=mock_message,
                document=document,
                dimensions=dimensions_list,
            )

        except HTTPException:
            raise
        except Exception as e:
            duration = time.time() - start_time
            audit_log(
                action="generate_document",
                input_summary=f"dimensions={request.dimensions}",
                output_summary="",
                duration=duration,
                status="failure",
                error_message=str(e),
                ip_address=client_ip,
            )
            logger.error(f"生成文档时出错: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"生成文档时出错: {str(e)}")

    @app.post("/api/verify", response_model=VerifyResponse, tags=["文档校验"])
    async def verify_document_api(request: VerifyRequest):
        """校验文档"""
        start_time = time.time()
        client_ip = "unknown"

        try:
            if not request.document:
                duration = time.time() - start_time
                audit_log(
                    action="verify_document",
                    input_summary=f"tolerance={request.tolerance}",
                    output_summary="",
                    duration=duration,
                    status="failure",
                    error_message="No document text provided",
                    ip_address=client_ip,
                )
                raise HTTPException(status_code=400, detail="没有提供要校验的文档文本")

            # 解析指标数据
            data = request.model_dump(exclude_none=True)
            indicators = parse_indicators_api(data)

            if not indicators:
                duration = time.time() - start_time
                audit_log(
                    action="verify_document",
                    input_summary=f"doc length={len(request.document)}",
                    output_summary="",
                    duration=duration,
                    status="failure",
                    error_message="No valid indicator data",
                    ip_address=client_ip,
                )
                raise HTTPException(status_code=400, detail="没有找到有效的指标数据")

            # 转换为指标字典
            indicator_dict = {}
            for ind in indicators:
                name = ind.get("indicator", "")
                value = ind.get("value", 0)
                try:
                    indicator_dict[name] = float(value)
                except (ValueError, TypeError):
                    continue

            # 执行校验
            results = verify_document(request.document, indicator_dict, tolerance=request.tolerance)

            # 生成报告
            text_report = generate_report(results, format="text")
            html_report = generate_html_report(results)
            json_report = generate_report(results, format="json")

            # 统计
            total = len(results)
            consistent = sum(1 for r in results if r.is_consistent)
            inconsistent = total - consistent
            consistency_rate = consistent / total if total > 0 else 0.0

            duration = time.time() - start_time
            audit_log(
                action="verify_document",
                input_summary=f"doc length={len(request.document)}, indicators={len(indicator_dict)}, tolerance={request.tolerance}",
                output_summary=f"{total} total, {consistent} consistent, {inconsistent} inconsistent, {consistency_rate*100:.1f}% consistency",
                duration=duration,
                status="success",
                ip_address=client_ip,
            )

            return VerifyResponse(
                success=True,
                summary=VerifySummary(
                    total=total,
                    consistent=consistent,
                    inconsistent=inconsistent,
                    consistency_rate=round(consistency_rate * 100, 2),
                ),
                text_report=text_report,
                html_report=html_report,
                json_report=json_report,
            )

        except HTTPException:
            raise
        except Exception as e:
            duration = time.time() - start_time
            audit_log(
                action="verify_document",
                input_summary=f"tolerance={request.tolerance}",
                output_summary="",
                duration=duration,
                status="failure",
                error_message=str(e),
                ip_address=client_ip,
            )
            logger.error(f"校验文档时出错: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"校验文档时出错: {str(e)}")

    @app.post("/api/pipeline", response_model=PipelineResponse, tags=["完整流程"])
    async def run_pipeline(request: PipelineRequest):
        """完整流程：生成 + 校验"""
        start_time = time.time()
        client_ip = "unknown"

        try:
            # 解析指标数据
            data = request.model_dump(exclude_none=True)
            indicators = parse_indicators_api(data)

            if not indicators:
                duration = time.time() - start_time
                audit_log(
                    action="pipeline",
                    input_summary=f"dimensions={request.dimensions}, provider={request.provider}",
                    output_summary="",
                    duration=duration,
                    status="failure",
                    error_message="No valid indicator data",
                    ip_address=client_ip,
                )
                raise HTTPException(status_code=400, detail="没有找到有效的指标数据")

            # 解析维度
            dimensions_str = request.dimensions
            if dimensions_str == "all":
                dimensions_list = ["medical_quality", "nursing", "infection_control", "medical_safety"]
            else:
                dimensions_list = [d.strip() for d in dimensions_str.split(",")]

            # 步骤1：生成文档
            use_mock = False
            mock_message = ""
            try:
                llm_client = create_llm_client(request.provider)
                generator = DocumentGenerator(llm_client=llm_client, model=request.model, provider=request.provider)
                document = generator.generate_full_document(
                    indicators=indicators,
                    dimensions=dimensions_list,
                )
                if not document or len(document.strip()) < 50:
                    logger.warning("文档内容过短，可能生成失败，使用模拟文档")
                    document = generate_mock_document(indicators, dimensions_list)
                    use_mock = True
                    mock_message = "模拟模式：LLM 未返回有效内容"
            except Exception as e:
                logger.warning(f"LLM API 调用失败，使用模拟文档: {e}")
                document = generate_mock_document(indicators, dimensions_list)
                use_mock = True
                mock_message = f"模拟模式：{str(e)}"

            # 步骤2：校验文档
            indicator_dict = {}
            for ind in indicators:
                name = ind.get("indicator", "")
                value = ind.get("value", 0)
                try:
                    indicator_dict[name] = float(value)
                except (ValueError, TypeError):
                    continue

            verification_results = verify_document(document, indicator_dict, tolerance=0.01)
            verification_html = generate_html_report(verification_results)

            # 统计
            total = len(verification_results)
            consistent = sum(1 for r in verification_results if r.is_consistent)
            inconsistent = total - consistent
            consistency_rate = consistent / total if total > 0 else 0.0

            duration = time.time() - start_time
            audit_log(
                action="pipeline",
                input_summary=f"indicators={len(indicators)}, dimensions={','.join(dimensions_list)}, model={request.model}, provider={request.provider}",
                output_summary=f"document={len(document)} chars, verification: {total} total, {consistent} consistent, {inconsistent} inconsistent",
                duration=duration,
                status="success",
                ip_address=client_ip,
            )

            return PipelineResponse(
                success=True,
                mock=use_mock,
                message=mock_message,
                document=document,
                verification_html=verification_html,
                summary=VerifySummary(
                    total=total,
                    consistent=consistent,
                    inconsistent=inconsistent,
                    consistency_rate=round(consistency_rate * 100, 2),
                ),
            )

        except HTTPException:
            raise
        except Exception as e:
            duration = time.time() - start_time
            audit_log(
                action="pipeline",
                input_summary=f"dimensions={request.dimensions}",
                output_summary="",
                duration=duration,
                status="failure",
                error_message=str(e),
                ip_address=client_ip,
            )
            logger.error(f"执行完整流程时出错: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"执行完整流程时出错: {str(e)}")

    @app.post("/api/stream-generate", tags=["文档生成"], response_class=StreamingResponse)
    async def stream_generate(request: Request):
        """流式生成评审文档（Server-Sent Events）"""
        try:
            # 解析请求体
            body = await request.json()
            data = body if isinstance(body, dict) else {}

            # 解析指标数据
            indicators = parse_indicators_api(data)

            if not indicators:
                error_data = json.dumps({"error": "没有找到有效的指标数据"}, ensure_ascii=False)
                async def error_generator():
                    yield f"event: error\ndata: {error_data}\n\n"
                return StreamingResponse(
                    error_generator(),
                    media_type="text/event-stream",
                    status_code=400,
                )

            # 解析维度
            dimensions_str = data.get("dimensions", "all")
            if dimensions_str == "all":
                dimensions_list = ["medical_quality", "nursing", "infection_control", "medical_safety"]
            else:
                dimensions_list = [d.strip() for d in dimensions_str.split(",")]

            # 获取模型参数
            model = data.get("model", "gpt-4o")
            provider = data.get("provider", "openai")

            # 构建 prompt
            prompt = render_prompt("multi_dimension_prompt", {
                "indicators": indicators,
                "dimensions": dimensions_list,
            })

            system_prompt = "你是一个专业的医院等级评审材料撰写助手，生成符合规范的评审文档。"

            # 尝试使用真实 LLM，如果失败则使用 mock
            try:
                llm_client = create_llm_client(provider)
                # 验证客户端是否可用
                _ = llm_client.api_key
                generator_fn = generate_streaming_sse
            except Exception as e:
                logger.warning(f"创建 LLM 客户端失败，使用模拟模式: {e}")
                generator_fn = generate_mock_streaming_sse

            async def async_generator():
                try:
                    for chunk in generator_fn(
                        prompt=prompt,
                        model=model,
                        provider=provider,
                        system_prompt=system_prompt,
                    ):
                        yield chunk
                except GeneratorExit:
                    logger.info("客户端断开连接，停止流式生成")
                except Exception as e:
                    logger.error(f"流式生成错误: {e}", exc_info=True)
                    error_data = json.dumps({"error": str(e)}, ensure_ascii=False)
                    yield f"event: error\ndata: {error_data}\n\n"

            return StreamingResponse(
                async_generator(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )

        except Exception as e:
            logger.error(f"流式生成路由出错: {e}", exc_info=True)
            error_data = json.dumps({"error": str(e)}, ensure_ascii=False)

            async def error_gen():
                yield f"event: error\ndata: {error_data}\n\n"

            return StreamingResponse(
                error_gen(),
                media_type="text/event-stream",
                status_code=500,
            )

    @app.get("/api/tasks", tags=["任务管理"])
    async def list_all_tasks(status: Optional[str] = None):
        """列出所有任务"""
        try:
            filter_status = None
            if status:
                filter_status = TaskStatus(status)
            tasks = list_tasks(filter_status)
            return {
                "success": True,
                "tasks": tasks,
                "total": len(tasks),
            }
        except Exception as e:
            logger.error(f"列出任务时出错: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"列出任务时出错: {str(e)}")

    @app.get("/api/task/{task_id}", tags=["任务管理"])
    async def get_task(task_id: str):
        """获取任务状态和结果"""
        try:
            task_info = get_task_info(task_id)
            if task_info is None:
                raise HTTPException(status_code=404, detail=f"任务 {task_id} 不存在")
            return {
                "success": True,
                "task": task_info,
            }
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"获取任务时出错: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"获取任务时出错: {str(e)}")

    @app.delete("/api/task/{task_id}", tags=["任务管理"])
    async def cancel_task_api(task_id: str):
        """取消任务"""
        try:
            success = cancel_task(task_id)
            if not success:
                raise HTTPException(status_code=400, detail=f"任务 {task_id} 无法取消（可能已完成或不存在）")
            return {
                "success": True,
                "message": f"任务 {task_id} 已取消",
            }
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"取消任务时出错: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"取消任务时出错: {str(e)}")

    @app.post("/api/task/generate", tags=["任务管理"])
    async def submit_generate_task(request: Request):
        """提交异步生成任务（立即返回 task_id）"""
        try:
            # 解析请求体
            body = await request.json()
            data = body if isinstance(body, dict) else {}

            # 解析指标数据
            indicators = parse_indicators_api(data)

            if not indicators:
                raise HTTPException(status_code=400, detail="没有找到有效的指标数据")

            # 解析维度
            dimensions_str = data.get("dimensions", "all")
            if dimensions_str == "all":
                dimensions_list = ["medical_quality", "nursing", "infection_control", "medical_safety"]
            else:
                dimensions_list = [d.strip() for d in dimensions_str.split(",")]

            # 获取模型参数
            model = data.get("model", "gpt-4o")
            provider = data.get("provider", "openai")

            # 创建任务描述
            description = f"生成文档: {', '.join(dimensions_list)}"

            def generate_task():
                """实际的生成任务"""
                try:
                    llm_client = create_llm_client(provider)
                    generator = DocumentGenerator(llm_client=llm_client, model=model, provider=provider)
                    document = generator.generate_full_document(
                        indicators=indicators,
                        dimensions=dimensions_list,
                    )
                    if not document or len(document.strip()) < 50:
                        document = generate_mock_document(indicators, dimensions_list)
                    return {
                        "document": document,
                        "dimensions": dimensions_list,
                        "model": model,
                        "provider": provider,
                    }
                except Exception as e:
                    logger.warning(f"异步生成任务 LLM 调用失败，使用模拟模式: {e}")
                    return {
                        "document": generate_mock_document(indicators, dimensions_list),
                        "dimensions": dimensions_list,
                        "model": model,
                        "provider": provider,
                        "mock": True,
                        "error": str(e),
                    }

            # 提交任务
            task_id = submit_task(generate_task, description=description)

            return {
                "success": True,
                "task_id": task_id,
                "message": "任务已提交，请使用 GET /api/task/{task_id} 查询状态",
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"提交任务时出错: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"提交任务时出错: {str(e)}")

    @app.post("/api/task/verify", tags=["任务管理"])
    async def submit_verify_task(request: Request):
        """提交异步校验任务（立即返回 task_id）"""
        try:
            # 解析请求体
            body = await request.json()
            data = body if isinstance(body, dict) else {}

            # 解析文档
            document = data.get("document", "")
            if not document:
                raise HTTPException(status_code=400, detail="没有提供要校验的文档文本")

            # 解析指标数据
            indicators = parse_indicators_api(data)
            if not indicators:
                raise HTTPException(status_code=400, detail="没有找到有效的指标数据")

            tolerance = data.get("tolerance", 0.01)

            description = "校验文档"

            def verify_task():
                """实际的校验任务"""
                # 转换为指标字典
                indicator_dict = {}
                for ind in indicators:
                    name = ind.get("indicator", "")
                    value = ind.get("value", 0)
                    try:
                        indicator_dict[name] = float(value)
                    except (ValueError, TypeError):
                        continue

                # 执行校验
                verification_results = verify_document(document, indicator_dict, tolerance=tolerance)

                # 生成报告
                text_report = generate_report(verification_results, format="text")
                html_report = generate_html_report(verification_results)
                json_report = generate_report(verification_results, format="json")

                # 统计
                total = len(verification_results)
                consistent = sum(1 for r in verification_results if r.is_consistent)
                inconsistent = total - consistent
                consistency_rate = consistent / total if total > 0 else 0.0

                return {
                    "text_report": text_report,
                    "html_report": html_report,
                    "json_report": json_report,
                    "summary": {
                        "total": total,
                        "consistent": consistent,
                        "inconsistent": inconsistent,
                        "consistency_rate": round(consistency_rate * 100, 2),
                    },
                }

            # 提交任务
            task_id = submit_task(verify_task, description=description)

            return {
                "success": True,
                "task_id": task_id,
                "message": "任务已提交，请使用 GET /api/task/{task_id} 查询状态",
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"提交校验任务时出错: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"提交校验任务时出错: {str(e)}")

    @app.get("/api/rate-limit-status", tags=["系统"])
    async def rate_limit_status(request: Request):
        """查看当前限流状态（仅供调试）"""
        client_ip = request.client.host if request.client else "unknown"
        current_time = time.time()
        minute_ago = current_time - 60

        if client_ip not in rate_limit_storage:
            return {"ip": client_ip, "requests_last_minute": 0, "limit": 60}

        recent_requests = [t for t in rate_limit_storage[client_ip] if t > minute_ago]
        return {
            "ip": client_ip,
            "requests_last_minute": len(recent_requests),
            "limit": 60
        }


# 创建应用实例
app = create_api_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
else:
    # 生产环境
    application = app