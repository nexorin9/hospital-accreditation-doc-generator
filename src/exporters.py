"""文档导出模块 - 将生成文档导出为多种格式"""
import os
import io
import json
import logging
from pathlib import Path
from typing import List, Optional, Union, Any

try:
    from docx import Document
    from docx.shared import Inches, Pt
    from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

from .verification_engine import VerificationResult
from .report_generator import generate_report, calculate_statistics, classify_severity, classify_indicator, format_value, IndicatorLevel

logger = logging.getLogger(__name__)


class ExportError(Exception):
    """导出错误"""
    pass


def export_to_txt(content: str, output_path: Union[str, Path]) -> None:
    """
    导出为纯文本格式

    Args:
        content: 文档内容
        output_path: 输出文件路径

    Raises:
        ExportError: 导出失败时抛出
    """
    if not content:
        raise ExportError("文档内容为空")

    output_path = Path(output_path)
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)
        logger.info(f"已导出 TXT 文档: {output_path}")
    except Exception as e:
        raise ExportError(f"TXT 导出失败: {e}")


def export_to_markdown(content: str, output_path: Union[str, Path]) -> None:
    """
    导出为 Markdown 格式（实际上与 TXT 相同，因为 Markdown 是纯文本）

    Args:
        content: 文档内容（Markdown 格式）
        output_path: 输出文件路径

    Raises:
        ExportError: 导出失败时抛出
    """
    if not content:
        raise ExportError("文档内容为空")

    output_path = Path(output_path)
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)
        logger.info(f"已导出 Markdown 文档: {output_path}")
    except Exception as e:
        raise ExportError(f"Markdown 导出失败: {e}")


def export_to_docx(content: str, output_path: Union[str, Path]) -> None:
    """
    导出为 Word 文档格式

    Args:
        content: 文档内容（支持 Markdown 格式）
        output_path: 输出文件路径

    Raises:
        ExportError: 导出失败时抛出
    """
    if not HAS_DOCX:
        raise ExportError("python-docx 未安装，请运行: pip install python-docx")

    if not content:
        raise ExportError("文档内容为空")

    output_path = Path(output_path)

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)

        doc = Document()

        # 设置默认字体（支持中文）
        style = doc.styles['Normal']
        style.font.name = 'Microsoft YaHei'
        style._element.rPr.rFonts.set('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}eastAsia', 'Microsoft YaHei')

        # 解析 Markdown 内容并转换
        lines = content.split('\n')
        for line in lines:
            # 标题处理
            if line.startswith('# '):
                heading = doc.add_heading(line[2:], level=1)
                heading.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
            elif line.startswith('## '):
                heading = doc.add_heading(line[3:], level=2)
            elif line.startswith('### '):
                heading = doc.add_heading(line[4:], level=3)
            elif line.startswith('#### '):
                heading = doc.add_heading(line[5:], level=4)
            # 列表处理
            elif line.startswith('- ') or line.startswith('* '):
                doc.add_paragraph(line[2:], style='List Bullet')
            # 数字列表
            elif line and line[0].isdigit() and '. ' in line[:4]:
                parts = line.split('. ', 1)
                if len(parts) == 2:
                    doc.add_paragraph(parts[1], style='List Number')
            # 分隔线
            elif line.strip() == '---':
                doc.add_paragraph('─' * 50)
            # 引用
            elif line.startswith('> '):
                p = doc.add_paragraph(line[2:])
                p_format = p.paragraph_format
                p_format.left_indent = Inches(0.3)
            # 普通段落
            else:
                if line.strip():
                    doc.add_paragraph(line)

        doc.save(str(output_path))
        logger.info(f"已导出 Word 文档: {output_path}")

    except Exception as e:
        raise ExportError(f"Word 文档导出失败: {e}")


def export_combined_report(
    generated_doc: str,
    verification_results: List[VerificationResult],
    output_path: Union[str, Path],
    include_document: bool = True,
    include_verification: bool = True
) -> None:
    """
    导出综合报告（包含生成的文档和校验结果）

    Args:
        generated_doc: 生成的文档内容
        verification_results: 校验结果列表
        output_path: 输出文件路径
        include_document: 是否包含原始文档
        include_verification: 是否包含校验报告

    Raises:
        ExportError: 导出失败时抛出
    """
    output_path = Path(output_path)
    ext = output_path.suffix.lower()

    if ext == '.docx':
        _export_combined_docx(
            generated_doc, verification_results, output_path,
            include_document, include_verification
        )
    else:
        # 其他格式使用文本模式
        _export_combined_text(
            generated_doc, verification_results, output_path,
            include_document, include_verification
        )


def _export_combined_text(
    generated_doc: str,
    verification_results: List[VerificationResult],
    output_path: Path,
    include_document: bool,
    include_verification: bool
) -> None:
    """导出综合文本报告"""
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)

        parts = []

        if include_document and generated_doc:
            parts.append("=" * 60)
            parts.append("【生成的评审文档】")
            parts.append("=" * 60)
            parts.append("")
            parts.append(generated_doc)

        if include_verification and verification_results:
            parts.append("")
            parts.append("")
            parts.append("=" * 60)
            parts.append("【校验报告】")
            parts.append("=" * 60)
            parts.append("")
            parts.append(generate_report(verification_results, format='text'))

        content = "\n".join(parts)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)

        logger.info(f"已导出综合报告: {output_path}")

    except Exception as e:
        raise ExportError(f"综合报告导出失败: {e}")


def _export_combined_docx(
    generated_doc: str,
    verification_results: List[VerificationResult],
    output_path: Path,
    include_document: bool,
    include_verification: bool
) -> None:
    """导出综合 Word 报告"""
    if not HAS_DOCX:
        raise ExportError("python-docx 未安装，请运行: pip install python-docx")

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)

        doc = Document()

        # 设置默认字体
        style = doc.styles['Normal']
        style.font.name = 'Microsoft YaHei'
        style._element.rPr.rFonts.set('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}eastAsia', 'Microsoft YaHei')

        # 添加标题
        title = doc.add_heading('医院等级评审材料综合报告', level=0)
        title.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

        if include_document and generated_doc:
            # 文档部分
            doc.add_heading('生成的评审文档', level=1)

            lines = generated_doc.split('\n')
            for line in lines:
                if line.startswith('# '):
                    heading = doc.add_heading(line[2:], level=2)
                elif line.startswith('## '):
                    heading = doc.add_heading(line[3:], level=3)
                elif line.startswith('### '):
                    heading = doc.add_heading(line[4:], level=4)
                elif line.startswith('- ') or line.startswith('* '):
                    doc.add_paragraph(line[2:], style='List Bullet')
                elif line.strip() == '---':
                    doc.add_paragraph('─' * 50)
                else:
                    if line.strip():
                        doc.add_paragraph(line)

        if include_verification and verification_results:
            # 校验报告部分
            doc.add_heading('校验报告', level=1)

            # 统计摘要
            stats = calculate_statistics(verification_results)

            # 添加统计卡片
            doc.add_paragraph()
            summary = doc.add_paragraph()
            summary.add_run('【统计摘要】\n').bold = True
            summary.add_run(f"总指标数: {stats['total']}\n")
            summary.add_run(f"一致数量: {stats['consistent']}\n")
            summary.add_run(f"不一致数量: {stats['inconsistent']}\n")
            summary.add_run(f"一致率: {stats['consistency_rate']:.2%}\n")

            doc.add_paragraph()

            # 按分类显示结果
            grouped = _group_results(verification_results)

            # 关键指标 - 严重偏差
            if grouped["critical_severe"]:
                doc.add_heading('关键指标 - 严重偏差', level=2)
                _add_verification_results_to_doc(doc, grouped["critical_severe"])

            # 关键指标 - 轻微偏差
            if grouped["critical_mild"]:
                doc.add_heading('关键指标 - 轻微偏差', level=2)
                _add_verification_results_to_doc(doc, grouped["critical_mild"])

            # 一般指标 - 严重偏差
            if grouped["general_severe"]:
                doc.add_heading('一般指标 - 严重偏差', level=2)
                _add_verification_results_to_doc(doc, grouped["general_severe"])

            # 一致指标
            if grouped["consistent"]:
                doc.add_heading(f'一致的指标 ({len(grouped["consistent"])} 项)', level=2)
                for r in grouped["consistent"]:
                    p = doc.add_paragraph()
                    p.add_run(f"✓ {r.indicator_name}: {format_value(r.source_value, r.indicator_type)}").bold = True

        doc.save(str(output_path))
        logger.info(f"已导出综合 Word 报告: {output_path}")

    except Exception as e:
        raise ExportError(f"综合 Word 报告导出失败: {e}")


def _group_results(results: List[VerificationResult]) -> dict:
    """分组校验结果"""
    grouped = {
        "critical_severe": [],
        "critical_mild": [],
        "critical_suspicious": [],
        "general_severe": [],
        "general_mild": [],
        "general_suspicious": [],
        "consistent": []
    }

    for r in results:
        if r.is_consistent:
            grouped["consistent"].append(r)
            continue

        level = classify_indicator(r.indicator_name)
        severity = classify_severity(r.deviation_rate)

        key = f"{level.value}_{severity.value}"
        if key in grouped:
            grouped[key].append(r)

    return grouped


def _add_verification_results_to_doc(doc, results: List[VerificationResult]) -> None:
    """将校验结果添加到 Word 文档"""
    for r in results:
        p = doc.add_paragraph()
        p.add_run(f"✗ {r.indicator_name}\n").bold = True
        p.add_run(f"  文本值: {format_value(r.text_value, r.indicator_type)}\n")
        p.add_run(f"  源数据: {format_value(r.source_value, r.indicator_type)}\n")
        p.add_run(f"  偏差率: {r.deviation_rate:.2%}\n")
        p.add_run(f"  文本片段: {r.text_excerpt}")


def get_available_formats() -> List[str]:
    """获取可用的导出格式列表"""
    formats = ['txt', 'md', 'markdown']
    if HAS_DOCX:
        formats.append('docx')
    return formats


def export_by_extension(content: str, output_path: Union[str, Path]) -> None:
    """
    根据文件扩展名自动选择导出格式

    Args:
        content: 文档内容
        output_path: 输出文件路径

    Raises:
        ExportError: 导出失败时抛出
    """
    output_path = Path(output_path)
    ext = output_path.suffix.lower()

    format_map = {
        '.txt': export_to_txt,
        '.md': export_to_markdown,
        '.markdown': export_to_markdown,
        '.docx': export_to_docx,
    }

    export_func = format_map.get(ext)
    if not export_func:
        raise ExportError(f"不支持的导出格式: {ext}，支持的格式: {list(format_map.keys())}")

    export_func(content, output_path)
