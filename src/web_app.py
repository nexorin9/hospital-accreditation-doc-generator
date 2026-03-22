"""Flask Web 应用 - 等级评审材料生成与校验系统"""
import os
import io
import json
import time
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

from flask import Flask, render_template, request, jsonify, flash, redirect, url_for, send_file, Response
from flask_cors import CORS
import pandas as pd

from src.document_generator import DocumentGenerator, GenerationResult
from src.verification_engine import verify_document, VerificationResult
from src.report_generator import generate_report, generate_html_report
from src.data_loader import load_csv, load_excel, normalize_dataframe, detect_column_types
from src.llm_client import create_llm_client
from src.streaming import generate_streaming_sse, generate_mock_streaming_sse
from src.error_handlers import register_flask_errorhandlers
from src.task_queue import submit_task, get_task_status, get_task_info, cancel_task
from src.audit import audit_log

logger = logging.getLogger(__name__)

# 获取项目根目录
PROJECT_ROOT = Path(__file__).parent.parent
TEMPLATES_DIR = PROJECT_ROOT / "templates" / "web"
UPLOAD_FOLDER = PROJECT_ROOT / "data" / "uploads"
MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB

# 确保上传目录存在
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)


def create_app() -> Flask:
    """创建并配置 Flask 应用"""
    app = Flask(
        __name__,
        template_folder=str(TEMPLATES_DIR),
        static_folder=str(TEMPLATES_DIR / "static"),
    )

    # 配置
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "hospital-accreditation-secret-key")
    app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
    app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)

    # 启用 CORS
    CORS(app, resources={r"/*": {"origins": "*"}})

    # 注册路由
    register_routes(app)

    return app


def register_routes(app: Flask):
    """注册所有路由"""
    # 注册全局错误处理器
    register_flask_errorhandlers(app)

    @app.route("/")
    def index():
        """首页 - 上传数据文件页面"""
        return render_template(
            "index.html",
            dimensions=[
                {"id": "medical_quality", "name": "医疗质量", "icon": "🏥"},
                {"id": "nursing", "name": "护理管理", "icon": "💉"},
                {"id": "infection_control", "name": "院感控制", "icon": "🦠"},
                {"id": "medical_safety", "name": "医疗安全管理", "icon": "🔒"},
                {"id": "all", "name": "全部维度", "icon": "📋"},
            ],
        )

    @app.route("/generate", methods=["POST"])
    def generate():
        """生成文档 - 接收指标数据，调用 document_generator"""
        start_time = time.time()
        client_ip = request.remote_addr or ""

        try:
            # 获取请求数据
            data = request.get_json() if request.is_json else request.form.to_dict()

            # 解析指标数据
            indicators = parse_indicators(data)
            if not indicators:
                duration = time.time() - start_time
                audit_log(
                    action="generate_document",
                    input_summary=f"dimensions={data.get('dimensions')}, ip={client_ip}",
                    output_summary="",
                    duration=duration,
                    status="failure",
                    error_message="No valid indicator data",
                    ip_address=client_ip,
                )
                return jsonify({"error": "没有找到有效的指标数据"}), 400

            # 获取维度参数
            dimensions = data.get("dimensions", "all")
            if dimensions == "all":
                dimensions_list = ["medical_quality", "nursing", "infection_control", "medical_safety"]
            else:
                dimensions_list = [d.strip() for d in dimensions.split(",")]

            # 获取模型参数
            model = data.get("model", "gpt-4o")
            provider = data.get("provider", "openai")

            # 创建文档生成器
            use_mock = False
            mock_message = ""
            try:
                llm_client = create_llm_client(provider)
                generator = DocumentGenerator(llm_client=llm_client, model=model, provider=provider)
            except Exception as e:
                logger.warning(f"创建 LLM 客户端失败，使用模拟模式: {e}")
                use_mock = True
                mock_message = "模拟模式：未配置真实 API key，仅返回示例文档"

            # 生成文档
            if use_mock:
                result = _generate_mock_document(indicators, dimensions_list)
            else:
                try:
                    result = generator.generate_full_document(
                        indicators=indicators,
                        dimensions=dimensions_list,
                    )
                    # 检查是否生成了有效内容
                    if not result or len(result.strip()) < 50:
                        logger.warning("文档内容过短，可能生成失败，使用模拟文档")
                        result = _generate_mock_document(indicators, dimensions_list)
                        use_mock = True
                        mock_message = "模拟模式：LLM 未返回有效内容，仅返回示例文档"
                except Exception as e:
                    logger.warning(f"LLM API 调用失败，使用模拟模式: {e}")
                    result = _generate_mock_document(indicators, dimensions_list)
                    use_mock = True
                    mock_message = "模拟模式：LLM API 调用失败，仅返回示例文档"

            duration = time.time() - start_time
            audit_log(
                action="generate_document",
                input_summary=f"indicators={len(indicators)}, dimensions={','.join(dimensions_list)}, model={model}, ip={client_ip}",
                output_summary=f"document length={len(result)} chars, mock={use_mock}",
                duration=duration,
                status="success",
                ip_address=client_ip,
            )

            return jsonify({
                "success": True,
                "mock": use_mock,
                "message": mock_message,
                "document": result,
                "dimensions": dimensions_list,
            })

        except Exception as e:
            duration = time.time() - start_time
            audit_log(
                action="generate_document",
                input_summary=f"ip={client_ip}",
                output_summary="",
                duration=duration,
                status="failure",
                error_message=str(e),
                ip_address=client_ip,
            )
            logger.error(f"生成文档时出错: {e}", exc_info=True)
            return jsonify({"error": f"生成文档时出错: {str(e)}"}), 500

    @app.route("/verify", methods=["POST"])
    def verify():
        """校验文档 - 接收文档文本和指标数据，返回校验报告"""
        start_time = time.time()
        client_ip = request.remote_addr or ""

        try:
            # 获取请求数据
            data = request.get_json() if request.is_json else request.form.to_dict()

            # 解析文档文本
            document_text = data.get("document", "")
            if not document_text:
                duration = time.time() - start_time
                audit_log(
                    action="verify_document",
                    input_summary=f"ip={client_ip}",
                    output_summary="",
                    duration=duration,
                    status="failure",
                    error_message="No document text provided",
                    ip_address=client_ip,
                )
                return jsonify({"error": "没有提供要校验的文档文本"}), 400

            # 解析指标数据
            indicators = parse_indicators(data)
            if not indicators:
                duration = time.time() - start_time
                audit_log(
                    action="verify_document",
                    input_summary=f"doc length={len(document_text)}, ip={client_ip}",
                    output_summary="",
                    duration=duration,
                    status="failure",
                    error_message="No valid indicator data",
                    ip_address=client_ip,
                )
                return jsonify({"error": "没有找到有效的指标数据"}), 400

            # 转换为指标字典
            indicator_dict = {}
            for ind in indicators:
                name = ind.get("indicator") or ind.get("name") or ind.get("指标名称", "")
                value = ind.get("value") or ind.get("数值") or 0
                try:
                    indicator_dict[name] = float(value)
                except (ValueError, TypeError):
                    continue

            # 执行校验
            results = verify_document(document_text, indicator_dict, tolerance=0.01)

            # 生成报告
            text_report = generate_report(results, format="text")
            html_report = generate_html_report(results)
            json_report = generate_report(results, format="json")

            # 统计信息
            total = len(results)
            consistent = sum(1 for r in results if r.is_consistent)
            inconsistent = total - consistent
            consistency_rate = consistent / total if total > 0 else 0.0

            duration = time.time() - start_time
            audit_log(
                action="verify_document",
                input_summary=f"doc length={len(document_text)}, indicators={len(indicator_dict)}, ip={client_ip}",
                output_summary=f"{total} total, {consistent} consistent, {inconsistent} inconsistent, {consistency_rate*100:.1f}% consistency",
                duration=duration,
                status="success",
                ip_address=client_ip,
            )

            return jsonify({
                "success": True,
                "summary": {
                    "total": total,
                    "consistent": consistent,
                    "inconsistent": inconsistent,
                    "consistency_rate": round(consistency_rate * 100, 2),
                },
                "text_report": text_report,
                "html_report": html_report,
                "json_report": json_report,
            })

        except Exception as e:
            duration = time.time() - start_time
            audit_log(
                action="verify_document",
                input_summary=f"ip={client_ip}",
                output_summary="",
                duration=duration,
                status="failure",
                error_message=str(e),
                ip_address=client_ip,
            )
            logger.error(f"校验文档时出错: {e}", exc_info=True)
            return jsonify({"error": f"校验文档时出错: {str(e)}"}), 500

    @app.route("/pipeline", methods=["POST"])
    def pipeline():
        """完整流程 - 生成 + 校验"""
        start_time = time.time()
        client_ip = request.remote_addr or ""

        try:
            # 获取请求数据
            data = request.get_json() if request.is_json else request.form.to_dict()

            # 解析指标数据
            indicators = parse_indicators(data)
            if not indicators:
                duration = time.time() - start_time
                audit_log(
                    action="pipeline",
                    input_summary=f"dimensions={data.get('dimensions')}, ip={client_ip}",
                    output_summary="",
                    duration=duration,
                    status="failure",
                    error_message="No valid indicator data",
                    ip_address=client_ip,
                )
                return jsonify({"error": "没有找到有效的指标数据"}), 400

            # 获取维度参数
            dimensions = data.get("dimensions", "all")
            if dimensions == "all":
                dimensions_list = ["medical_quality", "nursing", "infection_control", "medical_safety"]
            else:
                dimensions_list = [d.strip() for d in dimensions.split(",")]

            # 获取模型参数
            model = data.get("model", "gpt-4o")
            provider = data.get("provider", "openai")

            # 步骤1：生成文档
            use_mock = False
            try:
                llm_client = create_llm_client(provider)
                generator = DocumentGenerator(llm_client=llm_client, model=model, provider=provider)
                document = generator.generate_full_document(
                    indicators=indicators,
                    dimensions=dimensions_list,
                )
                # 检查是否生成了有效内容
                if not document or len(document.strip()) < 50:
                    logger.warning("文档内容过短，可能生成失败，使用模拟文档")
                    document = _generate_mock_document(indicators, dimensions_list)
                    use_mock = True
            except Exception as e:
                logger.warning(f"LLM 调用失败，使用模拟文档: {e}")
                document = _generate_mock_document(indicators, dimensions_list)
                use_mock = True

            # 步骤2：校验文档
            indicator_dict = {}
            for ind in indicators:
                name = ind.get("indicator") or ind.get("name") or ind.get("指标名称", "")
                value = ind.get("value") or ind.get("数值") or 0
                try:
                    indicator_dict[name] = float(value)
                except (ValueError, TypeError):
                    continue

            verification_results = verify_document(document, indicator_dict, tolerance=0.01)
            html_report = generate_html_report(verification_results)

            # 统计
            total = len(verification_results)
            consistent = sum(1 for r in verification_results if r.is_consistent)
            inconsistent = total - consistent
            consistency_rate = consistent / total if total > 0 else 0.0

            duration = time.time() - start_time
            audit_log(
                action="pipeline",
                input_summary=f"indicators={len(indicators)}, dimensions={','.join(dimensions_list)}, model={model}, ip={client_ip}",
                output_summary=f"document={len(document)} chars, verification: {total} total, {consistent} consistent, {inconsistent} inconsistent",
                duration=duration,
                status="success",
                ip_address=client_ip,
            )

            return jsonify({
                "success": True,
                "document": document,
                "verification_html": html_report,
                "summary": {
                    "total": total,
                    "consistent": consistent,
                    "inconsistent": inconsistent,
                    "consistency_rate": round(consistency_rate * 100, 2),
                },
            })

        except Exception as e:
            duration = time.time() - start_time
            audit_log(
                action="pipeline",
                input_summary=f"ip={client_ip}",
                output_summary="",
                duration=duration,
                status="failure",
                error_message=str(e),
                ip_address=client_ip,
            )
            logger.error(f"完整流程执行时出错: {e}", exc_info=True)
            return jsonify({"error": f"执行完整流程时出错: {str(e)}"}), 500

    @app.route("/stream-generate", methods=["POST"])
    def stream_generate():
        """流式生成文档 - 使用 SSE"""
        try:
            # 获取请求数据
            data = request.get_json() if request.is_json else request.form.to_dict()

            # 解析指标数据
            indicators = parse_indicators(data)
            if not indicators:
                return Response(
                    "event: error\ndata: {\"error\": \"没有找到有效的指标数据\"}\n\n",
                    mimetype="text/event-stream",
                    status=400,
                )

            # 获取维度参数
            dimensions = data.get("dimensions", "all")
            if dimensions == "all":
                dimensions_list = ["medical_quality", "nursing", "infection_control", "medical_safety"]
            else:
                dimensions_list = [d.strip() for d in dimensions.split(",")]

            # 获取模型参数
            model = data.get("model", "gpt-4o")
            provider = data.get("provider", "openai")

            # 构建 prompt
            from src.prompt_builder import render_prompt
            prompt = render_prompt("multi_dimension_prompt", {
                "indicators": indicators,
                "dimensions": dimensions_list,
            })

            # 尝试使用真实 LLM，如果失败则使用 mock
            use_mock = False
            try:
                llm_client = create_llm_client(provider)
                generator_fn = lambda: generate_streaming_sse(
                    prompt=prompt,
                    model=model,
                    provider=provider,
                    system_prompt="你是一个专业的医院等级评审材料撰写助手，生成符合规范的评审文档。",
                )
            except Exception as e:
                logger.warning(f"创建 LLM 客户端失败，使用模拟模式: {e}")
                use_mock = True
                generator_fn = lambda: generate_mock_streaming_sse(
                    prompt=prompt,
                    model=model,
                    provider=provider,
                )

            def generate():
                try:
                    gen = generator_fn()
                    for chunk in gen:
                        yield chunk
                except GeneratorExit:
                    logger.info("客户端断开连接，停止流式生成")
                except Exception as e:
                    logger.error(f"流式生成错误: {e}", exc_info=True)
                    import json
                    yield f"event: error\ndata: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"

            return Response(
                generate(),
                mimetype="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )

        except Exception as e:
            logger.error(f"流式生成路由出错: {e}", exc_info=True)
            import json
            return Response(
                f"event: error\ndata: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n",
                mimetype="text/event-stream",
                status=500,
            )

    @app.route("/upload", methods=["POST"])
    def upload():
        """处理文件上传"""
        start_time = time.time()
        client_ip = request.remote_addr or ""

        try:
            if "file" not in request.files:
                duration = time.time() - start_time
                audit_log(
                    action="upload_file",
                    input_summary=f"ip={client_ip}",
                    output_summary="",
                    duration=duration,
                    status="failure",
                    error_message="No file in request",
                    ip_address=client_ip,
                )
                return jsonify({"error": "没有上传文件"}), 400

            file = request.files["file"]
            if file.filename == "":
                duration = time.time() - start_time
                audit_log(
                    action="upload_file",
                    input_summary=f"ip={client_ip}",
                    output_summary="",
                    duration=duration,
                    status="failure",
                    error_message="No file selected",
                    ip_address=client_ip,
                )
                return jsonify({"error": "没有选择文件"}), 400

            # 保存文件
            filename = file.filename
            filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(filepath)

            # 读取并解析数据
            ext = Path(filename).suffix.lower()
            try:
                if ext == ".csv":
                    df = load_csv(filepath)
                elif ext in [".xlsx", ".xls"]:
                    df = load_excel(filepath)
                else:
                    duration = time.time() - start_time
                    audit_log(
                        action="upload_file",
                        input_summary=f"filename={filename}, ip={client_ip}",
                        output_summary="",
                        duration=duration,
                        status="failure",
                        error_message=f"Unsupported file type: {ext}",
                        ip_address=client_ip,
                    )
                    return jsonify({"error": f"不支持的文件类型: {ext}"}), 400

                # 标准化
                df = normalize_dataframe(df)

                # 转换为指标列表
                indicators = dataframe_to_indicators(df)

                duration = time.time() - start_time
                audit_log(
                    action="upload_file",
                    input_summary=f"filename={filename}, size={len(df)} rows, ip={client_ip}",
                    output_summary=f"parsed {len(indicators)} indicators",
                    duration=duration,
                    status="success",
                    ip_address=client_ip,
                )

                return jsonify({
                    "success": True,
                    "filename": filename,
                    "row_count": len(df),
                    "indicators": indicators[:10],  # 只返回前10条预览
                    "total_count": len(indicators),
                    "columns": list(df.columns),
                })

            except Exception as e:
                duration = time.time() - start_time
                audit_log(
                    action="upload_file",
                    input_summary=f"filename={filename}, ip={client_ip}",
                    output_summary="",
                    duration=duration,
                    status="failure",
                    error_message=str(e),
                    ip_address=client_ip,
                )
                return jsonify({"error": f"读取文件失败: {str(e)}"}), 500

        except Exception as e:
            duration = time.time() - start_time
            audit_log(
                action="upload_file",
                input_summary=f"ip={client_ip}",
                output_summary="",
                duration=duration,
                status="failure",
                error_message=str(e),
                ip_address=client_ip,
            )
            logger.error(f"上传文件时出错: {e}", exc_info=True)
            return jsonify({"error": f"上传文件时出错: {str(e)}"}), 500

    @app.route("/preview", methods=["POST"])
    def preview():
        """预览上传的文件内容"""
        try:
            data = request.get_json()
            filename = data.get("filename")
            if not filename:
                return jsonify({"error": "没有指定文件名"}), 400

            filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            if not os.path.exists(filepath):
                return jsonify({"error": "文件不存在"}), 404

            ext = Path(filename).suffix.lower()
            if ext == ".csv":
                df = load_csv(filepath)
            elif ext in [".xlsx", ".xls"]:
                df = load_excel(filepath)
            else:
                return jsonify({"error": f"不支持的文件类型: {ext}"}), 400

            df = normalize_dataframe(df)
            indicators = dataframe_to_indicators(df)

            return jsonify({
                "success": True,
                "indicators": indicators,
                "columns": list(df.columns),
            })

        except Exception as e:
            logger.error(f"预览文件时出错: {e}", exc_info=True)
            return jsonify({"error": f"预览文件时出错: {str(e)}"}), 500

    @app.route("/download/report/<format>", methods=["GET"])
    def download_report(format):
        """下载校验报告"""
        try:
            # 从会话或查询参数获取报告内容
            report_text = request.args.get("content", "")
            report_format = request.args.get("format", "html")

            if format == "txt" or format == "text":
                return send_file(
                    io.BytesIO(report_text.encode("utf-8")),
                    mimetype="text/plain; charset=utf-8",
                    as_attachment=True,
                    download_name=f"verification_report.{format}",
                )
            elif format == "json":
                return jsonify({"content": report_text})
            else:
                return jsonify({"error": f"不支持的下载格式: {format}"}), 400

        except Exception as e:
            logger.error(f"下载报告时出错: {e}", exc_info=True)
            return jsonify({"error": f"下载报告时出错: {str(e)}"}), 500

    @app.route("/health", methods=["GET"])
    def health():
        """健康检查"""
        return jsonify({"status": "ok", "service": "hospital-accreditation-web"})

    @app.route("/api/task/<task_id>", methods=["GET"])
    def get_task_status_api(task_id):
        """获取任务状态"""
        try:
            task_info = get_task_info(task_id)
            if task_info is None:
                return jsonify({"error": f"任务 {task_id} 不存在"}), 404
            return jsonify({
                "success": True,
                "task": task_info,
            })
        except Exception as e:
            logger.error(f"获取任务状态时出错: {e}", exc_info=True)
            return jsonify({"error": f"获取任务状态时出错: {str(e)}"}), 500

    @app.route("/api/task/<task_id>/cancel", methods=["POST"])
    def cancel_task_api(task_id):
        """取消任务"""
        try:
            success = cancel_task(task_id)
            if not success:
                return jsonify({"error": f"任务 {task_id} 无法取消（可能已完成或不存在）"}), 400
            return jsonify({
                "success": True,
                "message": f"任务 {task_id} 已取消",
            })
        except Exception as e:
            logger.error(f"取消任务时出错: {e}", exc_info=True)
            return jsonify({"error": f"取消任务时出错: {str(e)}"}), 500

    @app.route("/api/task/submit-generate", methods=["POST"])
    def submit_generate_task():
        """提交异步生成任务"""
        try:
            data = request.get_json() if request.is_json else request.form.to_dict()

            # 解析指标数据
            indicators = parse_indicators(data)
            if not indicators:
                return jsonify({"error": "没有找到有效的指标数据"}), 400

            # 获取维度参数
            dimensions = data.get("dimensions", "all")
            if dimensions == "all":
                dimensions_list = ["medical_quality", "nursing", "infection_control", "medical_safety"]
            else:
                dimensions_list = [d.strip() for d in dimensions.split(",")]

            # 获取模型参数
            model = data.get("model", "gpt-4o")
            provider = data.get("provider", "openai")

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
                        document = _generate_mock_document(indicators, dimensions_list)
                    return {
                        "document": document,
                        "dimensions": dimensions_list,
                        "model": model,
                        "provider": provider,
                    }
                except Exception as e:
                    logger.warning(f"异步生成任务 LLM 调用失败，使用模拟模式: {e}")
                    return {
                        "document": _generate_mock_document(indicators, dimensions_list),
                        "dimensions": dimensions_list,
                        "model": model,
                        "provider": provider,
                        "mock": True,
                        "error": str(e),
                    }

            # 提交任务
            task_id = submit_task(generate_task, description=description)

            return jsonify({
                "success": True,
                "task_id": task_id,
                "message": "任务已提交，请轮询 /api/task/{task_id} 查询状态",
            })

        except Exception as e:
            logger.error(f"提交任务时出错: {e}", exc_info=True)
            return jsonify({"error": f"提交任务时出错: {str(e)}"}), 500


def parse_indicators(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    解析指标数据，支持多种格式

    Args:
        data: 请求数据字典

    Returns:
        指标列表，每项包含 dimension, indicator, value, unit, period, category
    """
    indicators = []

    # 情况1：indicators 字段（直接是列表）
    if "indicators" in data:
        ind_data = data["indicators"]
        if isinstance(ind_data, list):
            indicators.extend(ind_data)

    # 情况2：JSON 字符串
    if not indicators and "indicators_json" in data:
        try:
            ind_data = json.loads(data["indicators_json"])
            if isinstance(ind_data, list):
                indicators.extend(ind_data)
        except (json.JSONDecodeError, TypeError):
            pass

    # 情况3：分别指定维度
    if not indicators:
        for dim in ["medical_quality", "nursing", "infection_control", "medical_safety"]:
            dim_key = f"indicators_{dim}"
            if dim_key in data:
                try:
                    dim_inds = json.loads(data[dim_key]) if isinstance(data[dim_key], str) else data[dim_key]
                    if isinstance(dim_inds, list):
                        for ind in dim_inds:
                            ind["dimension"] = dim
                            indicators.append(ind)
                except (json.JSONDecodeError, TypeError):
                    pass

    # 情况4：从上传的文件读取（通过 filename）
    if not indicators and "filename" in data:
        filename = data["filename"]
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        if os.path.exists(filepath):
            try:
                ext = Path(filename).suffix.lower()
                if ext == ".csv":
                    df = load_csv(filepath)
                elif ext in [".xlsx", ".xls"]:
                    df = load_excel(filepath)
                else:
                    return []
                df = normalize_dataframe(df)
                indicators = dataframe_to_indicators(df)
            except Exception:
                pass

    # 情况5：从 data_fields 解析（表单提交）
    if not indicators:
        indicator_list = []
        for key, value in data.items():
            if key.startswith("indicator_"):
                indicator_list.append(value)
        if indicator_list:
            indicators = indicator_list

    # 标准化指标格式
    normalized = []
    for ind in indicators:
        if isinstance(ind, dict):
            normalized_ind = {
                "dimension": ind.get("dimension", "medical_quality"),
                "indicator": ind.get("indicator") or ind.get("name") or ind.get("指标名称", ""),
                "value": ind.get("value") or ind.get("数值") or ind.get("value", 0),
                "unit": ind.get("unit") or ind.get("单位") or ind.get("unit", ""),
                "period": ind.get("period") or ind.get("period") or ind.get("周期", "2024年"),
                "category": ind.get("category") or ind.get("类别") or ind.get("category", ""),
            }
            if normalized_ind["indicator"]:  # 只添加有效的指标
                normalized.append(normalized_ind)

    return normalized


def dataframe_to_indicators(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """
    将 DataFrame 转换为指标列表格式

    Args:
        df: 标准化后的 DataFrame

    Returns:
        指标列表
    """
    indicators = []
    types = detect_column_types(df)

    # 尝试识别各列的含义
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

    # 如果没有识别出名称列，使用第一个文本列
    if name_col is None:
        text_cols = types.get("text", [])
        if text_cols:
            name_col = text_cols[0]

    # 如果没有识别出数值列，使用第二个数值列（如果有）
    if value_col is None:
        numeric_cols = types.get("numeric", [])
        if len(numeric_cols) > 1:
            value_col = numeric_cols[1]
        elif numeric_cols:
            value_col = numeric_cols[0]

    # 转换每一行
    for _, row in df.iterrows():
        ind = {}

        if name_col and name_col in row:
            ind["indicator"] = str(row[name_col])
        elif name_col is None:
            # 使用第一列作为名称
            if df.columns[0] in row:
                ind["indicator"] = str(row[df.columns[0]])

        if value_col and value_col in row:
            ind["value"] = row[value_col]
        elif value_col is None:
            # 尝试使用数值列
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


def _generate_mock_document(indicators: List[Dict[str, Any]], dimensions: List[str]) -> str:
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
            dim_indicators = indicators  # 回退到所有指标

        parts.append(f"\n## {dim_names.get(dim, dim)}\n")

        for ind in dim_indicators[:5]:  # 每个维度最多5条
            name = ind.get("indicator", "未知指标")
            value = ind.get("value", "N/A")
            unit = ind.get("unit", "")
            period = ind.get("period", "2024年")
            parts.append(f"**{name}**：{value}{unit}（{period}）\n")

        parts.append("\n---\n")

    parts.append("\n*注：此为模拟文档，实际使用请配置真实的 API key*")
    return "".join(parts)


# 创建应用实例
app = create_app()


if __name__ == "__main__":
    # 开发环境运行
    app.run(host="0.0.0.0", port=5000, debug=True)
else:
    # 生产环境
    application = app