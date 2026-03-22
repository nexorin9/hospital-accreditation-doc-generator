"""CLI 主入口 - 等级评审材料自动生成与校验系统"""
import sys
import os
import json
import time
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any

import click

# 添加 src 目录到路径以支持相对导入
sys.path.insert(0, str(Path(__file__).parent))

from src.data_loader import load_and_process, DataLoadError
from src.document_generator import DocumentGenerator, DEFAULT_DIMENSIONS
from src.verification_engine import verify_document
from src.report_generator import generate_report
from src.data_aggregator import load_indicator_dict
from src.config import load_config, validate_config
from src.settings import load_settings, save_settings, UserSettings, get_settings_info, reset_settings
from src.logger import setup_logging, get_logger
from src.errors import (
    DataLoadError as NewDataLoadError,
    LLMAPIError,
    VerificationError,
    ConfigurationError,
    ValidationError,
    ExportError,
    DocumentGenerationError,
)
from src.error_handlers import register_flask_errorhandlers
from src.audit import audit_log


# 支持的维度列表
DIMENSION_CHOICES = ['medical_quality', 'nursing', 'infection_control', 'medical_safety', 'all']
DIMENSION_DISPLAY = {
    'medical_quality': '医疗质量',
    'nursing': '护理管理',
    'infection_control': '院感控制',
    'medical_safety': '医疗安全管理',
}


def parse_dimensions(dimensions_str: Optional[str]) -> List[str]:
    """解析维度参数字符串"""
    if not dimensions_str or dimensions_str.lower() == 'all':
        return DEFAULT_DIMENSIONS

    dims = []
    for d in dimensions_str.split(','):
        d = d.strip()
        if d in DIMENSION_DISPLAY:
            dims.append(d)
        elif d.lower() == 'all':
            dims.extend(DEFAULT_DIMENSIONS)
        # 支持中文名转英
        for eng, chn in DIMENSION_DISPLAY.items():
            if chn == d:
                dims.append(eng)
                break
    return list(set(dims))  # 去重


def load_indicators_from_file(file_path: str) -> List[Dict[str, Any]]:
    """从文件加载指标数据"""
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext == '.json':
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
            elif isinstance(data, dict) and 'indicators' in data:
                return data['indicators']
            else:
                # 转换为列表格式
                return [{'dimension': v.get('dimension', 'medical_quality'),
                         'indicator': k,
                         'value': v.get('value', v),
                         'unit': v.get('unit', ''),
                         'period': v.get('period', '')}
                        for k, v in data.items()]
    else:
        # CSV 或 Excel
        df = load_and_process(file_path, normalize=True)

        # 转换为文档生成器需要的格式
        indicators = []
        for _, row in df.iterrows():
            ind = {
                'dimension': str(row.get('dimension', 'medical_quality')).strip(),
                'indicator': str(row.get('indicator', row.get('name', ''))).strip(),
                'value': row.get('value', row.get('数值', row.get('val', 0))),
                'unit': str(row.get('unit', row.get('单位', ''))).strip(),
                'period': str(row.get('period', row.get('期间', ''))).strip(),
            }
            # 处理数值类型
            try:
                ind['value'] = float(ind['value'])
            except (ValueError, TypeError):
                pass
            indicators.append(ind)

        return indicators


def load_indicator_dict_from_file(file_path: str) -> Dict[str, float]:
    """从文件加载指标字典（用于校验）"""
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext == '.json':
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, dict):
                if 'indicators' in data:
                    data = data['indicators']
                return {k: float(v['value'] if isinstance(v, dict) else v)
                        for k, v in data.items()}
            return {}
    else:
        # CSV/Excel
        df = load_and_process(file_path, normalize=True)

        # 假设 structure: dimension, indicator, value
        result = {}
        for _, row in df.iterrows():
            name = str(row.get('indicator', row.get('name', ''))).strip()
            if not name:
                continue
            val = row.get('value', row.get('数值', 0))
            try:
                result[name] = float(val)
            except (ValueError, TypeError):
                pass
        return result


def resolve_provider_and_model(model: Optional[str]) -> tuple:
    """根据 model 参数解析 provider 和 model_name"""
    if not model:
        model = os.getenv('LLM_MODEL_DEFAULT', 'gpt-4o')

    # 判断 provider
    if model.startswith('claude') or model.startswith('anthropic'):
        provider = 'anthropic'
    elif model.startswith('ollama') or model.startswith('qwen') or model.startswith('local'):
        provider = 'local'
    else:
        provider = 'openai'

    return provider, model


# ============================================================================
# CLI 命令组
# ============================================================================

@click.group(help='🏥 等级评审材料自动生成与校验系统')
@click.option('--verbose', '-v', is_flag=True, help='显示详细日志（DEBUG 级别）')
@click.option('--log-level',
              type=click.Choice(['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'],
                               case_sensitive=False),
              default='INFO',
              help='日志级别（默认 INFO）')
@click.option('--log-json', is_flag=True, help='输出 JSON 格式日志')
@click.pass_context
def cli(ctx, verbose, log_level, log_json):
    """CLI 主入口"""
    ctx.ensure_object(dict)
    # verbose 优先于 log-level
    if verbose:
        log_level = 'DEBUG'
    setup_logging(level=log_level, log_json=log_json)
    ctx.obj['verbose'] = verbose
    ctx.obj['log_level'] = log_level


# ============================================================================
# config 子命令
# ============================================================================

@cli.group('config', help='配置管理命令')
def config_group():
    """配置管理"""
    pass


@config_group.command('save', help='保存当前配置到文件')
@click.option('--path', '-p', 'config_path', required=True, help='配置文件路径')
@click.option('--include-api-keys', is_flag=True, default=False, help='是否包含 API keys（会加密存储）')
def save_config(config_path, include_api_keys):
    """保存当前配置"""
    settings = UserSettings()
    # 从环境变量填充默认配置
    settings.openai_api_key = os.getenv("OPENAI_API_KEY") if include_api_keys else None
    settings.anthropic_api_key = os.getenv("ANTHROPIC_API_KEY") if include_api_keys else None
    settings.default_model = os.getenv("LLM_MODEL_DEFAULT", "gpt-4o")
    settings.default_output_dir = os.getenv("DEFAULT_OUTPUT_DIR", "./output")
    settings.default_source_type = os.getenv("SOURCE_TYPE", "csv")
    settings.default_file_path = os.getenv("FILE_PATH")

    if save_settings(settings, config_path):
        click.echo(f'✓ 配置已保存到: {config_path}')
        if include_api_keys:
            click.echo('  (API keys 已加密存储)')
    else:
        click.echo(f'✗ 配置保存失败', err=True)
        sys.exit(1)


@config_group.command('load', help='从文件加载配置')
@click.option('--path', '-p', 'config_path', default=None, help='配置文件路径（默认使用用户目录）')
def load_config(config_path):
    """加载配置"""
    settings = load_settings(config_path)
    path_display = config_path if config_path else "默认位置"
    click.echo(f'✓ 配置已从: {path_display} 加载')
    click.echo(f'  - 默认模型: {settings.default_model}')
    click.echo(f'  - 提供商: {settings.default_provider}')
    click.echo(f'  - 输出目录: {settings.default_output_dir}')
    click.echo(f'  - 报告格式: {settings.default_report_format}')
    if settings.openai_api_key:
        click.echo(f'  - OpenAI API Key: 已设置')
    else:
        click.echo(f'  - OpenAI API Key: 未设置')
    if settings.anthropic_api_key:
        click.echo(f'  - Anthropic API Key: 已设置')
    else:
        click.echo(f'  - Anthropic API Key: 未设置')


@config_group.command('info', help='显示当前配置信息')
def config_info():
    """显示配置信息"""
    info = get_settings_info()
    click.echo('配置信息:')
    click.echo(f'  - 配置文件: {info["config_path"]}')
    click.echo(f'  - 存在: {"是" if info["exists"] else "否"}')
    click.echo(f'  - OpenAI API Key: {"已设置" if info["has_openai_key"] else "未设置"}')
    click.echo(f'  - Anthropic API Key: {"已设置" if info["has_anthropic_key"] else "未设置"}')
    click.echo(f'  - 默认模型: {info["default_model"]}')
    click.echo(f'  - 默认提供商: {info["default_provider"]}')
    click.echo(f'  - 最近使用维度数: {info["recent_dimensions_count"]}')
    click.echo(f'  - 最近使用文件数: {info["recent_files_count"]}')


@config_group.command('reset', help='重置配置为默认值')
@click.option('--path', '-p', 'config_path', default=None, help='配置文件路径（默认重置用户目录配置）')
@click.confirmation_option(prompt='确定要重置配置吗？')
def reset_config(config_path):
    """重置配置"""
    if reset_settings(config_path):
        click.echo('✓ 配置已重置')
    else:
        click.echo('✗ 配置重置失败', err=True)
        sys.exit(1)


# ============================================================================
# generate 子命令
# ============================================================================

@cli.command('generate', help='从指标数据生成评审文档')
@click.option('--input', '-i', 'input_file', required=True, help='指标数据文件（CSV/Excel/JSON）')
@click.option('--output', '-o', 'output_file', required=True, help='输出文档路径（.txt/.md）')
@click.option('--dimensions', '-d', default='all', help='维度列表，逗号分隔（medical_quality/nursing/infection_control/medical_safety/all）')
@click.option('--model', '-m', default=None, help='LLM 模型（默认从环境变量或 gpt-4o）')
@click.option('--dry-run', is_flag=True, help='仅验证数据，不调用 LLM')
@click.pass_context
def generate(ctx, input_file, output_file, dimensions, model, dry_run):
    """生成评审文档"""
    logger = logging.getLogger('cli.generate')
    start_time = time.time()

    try:
        # 加载指标数据
        logger.info(f'加载指标数据: {input_file}')
        indicators = load_indicators_from_file(input_file)
        logger.info(f'成功加载 {len(indicators)} 条指标')

        if not indicators:
            click.echo('错误: 未找到有效指标数据', err=True)
            return 1

        # 解析维度
        dims = parse_dimensions(dimensions)
        logger.info(f'生成维度: {", ".join(dims)}')

        # Dry-run 模式
        if dry_run:
            duration = time.time() - start_time
            audit_log(
                action="generate_document",
                input_summary=f"file={input_file}, dimensions={dimensions}, dry_run=true",
                output_summary=f"validated {len(indicators)} indicators",
                duration=duration,
                status="success",
            )
            click.echo('✓ [Dry-run] 数据验证通过')
            click.echo(f'  - 输入文件: {input_file}')
            click.echo(f'  - 输出文件: {output_file}')
            click.echo(f'  - 指标数量: {len(indicators)}')
            click.echo(f'  - 维度列表: {", ".join(dims)}')
            return 0

        # 解析模型
        provider, model_name = resolve_provider_and_model(model)
        logger.info(f'使用模型: {model_name} (provider: {provider})')

        # 创建文档生成器
        generator = DocumentGenerator(
            model=model_name,
            provider=provider,
            progress_callback=lambda msg, cur, tot: logger.info(f'{msg} [{cur}/{tot}]')
        )

        # 生成文档
        click.echo(f'开始生成文档（维度: {", ".join(dims)}）...')

        full_doc = generator.generate_full_document(
            indicators=indicators,
            dimensions=dims
        )

        # 保存结果
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(full_doc)

        duration = time.time() - start_time
        audit_log(
            action="generate_document",
            input_summary=f"file={input_file}, dimensions={','.join(dims)}, model={model_name}",
            output_summary=f"document length={len(full_doc)} chars",
            duration=duration,
            status="success",
        )

        click.echo(f'✓ 文档已生成: {output_path}')
        return 0

    except DataLoadError as e:
        duration = time.time() - start_time
        audit_log(
            action="generate_document",
            input_summary=f"file={input_file}",
            output_summary="",
            duration=duration,
            status="failure",
            error_message=str(e),
        )
        logger.error(f'数据加载失败: {e}')
        click.echo(f'错误: 数据加载失败 - {e}', err=True)
        return 1
    except FileNotFoundError as e:
        duration = time.time() - start_time
        audit_log(
            action="generate_document",
            input_summary=f"file={input_file}",
            output_summary="",
            duration=duration,
            status="failure",
            error_message=str(e),
        )
        logger.error(f'文件不存在: {e}')
        click.echo(f'错误: 文件不存在 - {e}', err=True)
        return 1
    except Exception as e:
        duration = time.time() - start_time
        audit_log(
            action="generate_document",
            input_summary=f"file={input_file}",
            output_summary="",
            duration=duration,
            status="failure",
            error_message=str(e),
        )
        logger.exception(f'生成失败: {e}')
        click.echo(f'错误: 生成失败 - {e}', err=True)
        return 1


# ============================================================================
# verify 子命令
# ============================================================================

@cli.command('verify', help='校验文档中的数值与源数据是否一致')
@click.option('--document', '-d', 'doc_file', required=True, help='待校验的文档文件')
@click.option('--indicators', '-i', 'ind_file', required=True, help='源指标数据文件（CSV/Excel/JSON）')
@click.option('--output', '-o', 'output_file', default=None, help='校验报告输出路径（默认输出到控制台）')
@click.option('--format', '-f', 'report_format',
              type=click.Choice(['text', 'json', 'html', 'csv'], case_sensitive=False),
              default='text', help='报告格式')
@click.option('--tolerance', '-t', type=float, default=0.01, help='容差率（默认 1%）')
@click.pass_context
def verify(ctx, doc_file, ind_file, output_file, report_format, tolerance):
    """校验文档"""
    logger = logging.getLogger('cli.verify')
    start_time = time.time()

    try:
        # 读取文档
        logger.info(f'读取文档: {doc_file}')
        with open(doc_file, 'r', encoding='utf-8') as f:
            doc_text = f.read()
        logger.info(f'文档长度: {len(doc_text)} 字符')

        # 加载指标数据
        logger.info(f'加载源指标: {ind_file}')
        indicator_dict = load_indicator_dict_from_file(ind_file)
        logger.info(f'加载 {len(indicator_dict)} 个指标')

        if not indicator_dict:
            duration = time.time() - start_time
            audit_log(
                action="verify_document",
                input_summary=f"document={doc_file}, indicators={ind_file}",
                output_summary="",
                duration=duration,
                status="failure",
                error_message="No valid indicator data",
            )
            click.echo('错误: 未找到有效指标数据', err=True)
            return 1

        # 校验
        click.echo('开始校验文档...')
        results = verify_document(doc_text, indicator_dict, tolerance=tolerance)
        logger.info(f'校验完成: {len(results)} 个结果')

        # 生成报告
        report = generate_report(results, format=report_format)

        # 输出
        if output_file:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            if report_format == 'json':
                with open(output_path, 'w', encoding='utf-8') as f:
                    json.dump(report, f, ensure_ascii=False, indent=2)
            else:
                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write(report)
            click.echo(f'✓ 报告已生成: {output_path}')
        else:
            click.echo(report)

        # 统计摘要
        consistent = sum(1 for r in results if r.is_consistent)
        inconsistent = len(results) - consistent
        rate = consistent / len(results) * 100 if results else 0

        click.echo(f'\n统计: 共 {len(results)} 项, 一致 {consistent}, 不一致 {inconsistent}, 一致率 {rate:.1f}%')

        duration = time.time() - start_time
        severe = [r for r in results if not r.is_consistent and r.deviation_rate > 0.1]

        audit_log(
            action="verify_document",
            input_summary=f"document={doc_file}, indicators={ind_file}, tolerance={tolerance}",
            output_summary=f"{len(results)} total, {consistent} consistent, {inconsistent} inconsistent, {rate:.1f}% consistency",
            duration=duration,
            status="failure" if severe else "success",
        )

        # 如果有严重偏差，返回非零退出码
        if severe:
            click.echo(f'⚠ 警告: 发现 {len(severe)} 项严重偏差（>10%）', err=True)
            return 2

        return 0

    except FileNotFoundError as e:
        duration = time.time() - start_time
        audit_log(
            action="verify_document",
            input_summary=f"document={doc_file}, indicators={ind_file}",
            output_summary="",
            duration=duration,
            status="failure",
            error_message=str(e),
        )
        logger.error(f'文件不存在: {e}')
        click.echo(f'错误: 文件不存在 - {e}', err=True)
        return 1
    except Exception as e:
        duration = time.time() - start_time
        audit_log(
            action="verify_document",
            input_summary=f"document={doc_file}, indicators={ind_file}",
            output_summary="",
            duration=duration,
            status="failure",
            error_message=str(e),
        )
        logger.exception(f'校验失败: {e}')
        click.echo(f'错误: 校验失败 - {e}', err=True)
        return 1


# ============================================================================
# pipeline 子命令
# ============================================================================

@cli.command('pipeline', help='完整流程：生成文档 + 校验')
@click.option('--data-source', '-s', 'data_source', required=True, help='指标数据文件（CSV/Excel/JSON）')
@click.option('--output-dir', '-o', 'output_dir', default='./output', help='输出目录')
@click.option('--report-format', '-f', 'report_format',
              type=click.Choice(['text', 'json', 'html', 'csv'], case_sensitive=False),
              default='text', help='报告格式')
@click.option('--dimensions', '-d', default='all', help='维度列表')
@click.option('--model', '-m', default=None, help='LLM 模型')
@click.option('--dry-run', is_flag=True, help='仅验证数据，不调用 LLM')
@click.pass_context
def pipeline(ctx, data_source, output_dir, report_format, dimensions, model, dry_run):
    """完整流程：生成 + 校验"""
    logger = logging.getLogger('cli.pipeline')
    verbose = ctx.obj.get('verbose', False)
    start_time = time.time()

    try:
        # 加载指标数据
        logger.info(f'加载指标数据: {data_source}')
        indicators = load_indicators_from_file(data_source)
        logger.info(f'成功加载 {len(indicators)} 条指标')

        if not indicators:
            duration = time.time() - start_time
            audit_log(
                action="pipeline",
                input_summary=f"data_source={data_source}, dimensions={dimensions}",
                output_summary="",
                duration=duration,
                status="failure",
                error_message="No valid indicator data",
            )
            click.echo('错误: 未找到有效指标数据', err=True)
            return 1

        # 解析维度
        dims = parse_dimensions(dimensions)
        logger.info(f'生成维度: {", ".join(dims)}')

        # 创建输出目录
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        # 生成文档
        doc_output = output_path / 'generated_document.md'

        if dry_run:
            duration = time.time() - start_time
            audit_log(
                action="pipeline",
                input_summary=f"data_source={data_source}, dimensions={dimensions}, dry_run=true",
                output_summary=f"validated {len(indicators)} indicators",
                duration=duration,
                status="success",
            )
            click.echo('✓ [Dry-run] 数据验证通过')
            click.echo(f'  - 数据源: {data_source}')
            click.echo(f'  - 输出目录: {output_dir}')
            click.echo(f'  - 报告格式: {report_format}')
            click.echo(f'  - 指标数量: {len(indicators)}')
            click.echo(f'  - 维度列表: {", ".join(dims)}')
            return 0

        # 解析模型
        provider, model_name = resolve_provider_and_model(model)
        logger.info(f'使用模型: {model_name} (provider: {provider})')

        # 创建文档生成器
        generator = DocumentGenerator(
            model=model_name,
            provider=provider,
            progress_callback=lambda msg, cur, tot: logger.info(f'{msg} [{cur}/{tot}]')
        )

        click.echo(f'开始生成文档（维度: {", ".join(dims)}）...')

        full_doc = generator.generate_full_document(
            indicators=indicators,
            dimensions=dims
        )

        # 保存文档
        with open(doc_output, 'w', encoding='utf-8') as f:
            f.write(full_doc)
        click.echo(f'✓ 文档已生成: {doc_output}')

        # 提取指标字典用于校验
        indicator_dict = {}
        for ind in indicators:
            name = ind.get('indicator', '')
            val = ind.get('value', 0)
            if name:
                try:
                    indicator_dict[name] = float(val)
                except (ValueError, TypeError):
                    pass

        # 校验
        click.echo('开始校验文档...')
        results = verify_document(full_doc, indicator_dict, tolerance=0.01)

        # 生成报告
        report = generate_report(results, format=report_format)

        # 保存报告
        report_output = output_path / f'verification_report.{report_format}'
        if report_format == 'json':
            with open(report_output, 'w', encoding='utf-8') as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
        else:
            with open(report_output, 'w', encoding='utf-8') as f:
                f.write(report)
        click.echo(f'✓ 报告已生成: {report_output}')

        # 统计摘要
        consistent = sum(1 for r in results if r.is_consistent)
        inconsistent = len(results) - consistent
        rate = consistent / len(results) * 100 if results else 0

        click.echo(f'\n统计: 共 {len(results)} 项, 一致 {consistent}, 不一致 {inconsistent}, 一致率 {rate:.1f}%')

        if verbose:
            click.echo(f'\n输出文件:')
            click.echo(f'  - 文档: {doc_output}')
            click.echo(f'  - 报告: {report_output}')

        duration = time.time() - start_time
        severe = [r for r in results if not r.is_consistent and r.deviation_rate > 0.1]

        audit_log(
            action="pipeline",
            input_summary=f"data_source={data_source}, dimensions={','.join(dims)}, model={model_name}",
            output_summary=f"document={len(full_doc)} chars, verification: {len(results)} total, {consistent} consistent, {inconsistent} inconsistent",
            duration=duration,
            status="failure" if severe else "success",
        )

        # 如果有严重偏差，返回非零退出码
        if severe:
            click.echo(f'⚠ 警告: 发现 {len(severe)} 项严重偏差（>10%）', err=True)
            return 2

        return 0

    except DataLoadError as e:
        duration = time.time() - start_time
        audit_log(
            action="pipeline",
            input_summary=f"data_source={data_source}",
            output_summary="",
            duration=duration,
            status="failure",
            error_message=str(e),
        )
        logger.error(f'数据加载失败: {e}')
        click.echo(f'错误: 数据加载失败 - {e}', err=True)
        return 1
    except FileNotFoundError as e:
        duration = time.time() - start_time
        audit_log(
            action="pipeline",
            input_summary=f"data_source={data_source}",
            output_summary="",
            duration=duration,
            status="failure",
            error_message=str(e),
        )
        logger.error(f'文件不存在: {e}')
        click.echo(f'错误: 文件不存在 - {e}', err=True)
        return 1
    except Exception as e:
        duration = time.time() - start_time
        audit_log(
            action="pipeline",
            input_summary=f"data_source={data_source}",
            output_summary="",
            duration=duration,
            status="failure",
            error_message=str(e),
        )
        logger.exception(f'流程执行失败: {e}')
        click.echo(f'错误: 流程执行失败 - {e}', err=True)
        return 1


# ============================================================================
# 主入口
# ============================================================================

def main():
    """CLI 主入口函数"""
    logger = get_logger(__name__)
    try:
        cli(obj={})
    except KeyboardInterrupt:
        click.echo('\n操作已取消', err=True)
        sys.exit(130)
    except (DataLoadError, LLMAPIError, VerificationError,
            ConfigurationError, ValidationError, ExportError,
            DocumentGenerationError) as e:
        logger.error(f"业务错误 [{e.code}]: {e.message}")
        click.echo(f'错误: {e}', err=True)
        sys.exit(1)
    except Exception as e:
        logger.exception(f"未预期的错误: {e}")
        click.echo(f'致命错误: {e}', err=True)
        sys.exit(1)


if __name__ == '__main__':
    main()