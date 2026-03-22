"""Prompt 模板渲染模块 - 使用 Jinja2 渲染评审材料 prompt"""
import os
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List

from jinja2 import Environment, FileSystemLoader, select_autoescape, TemplateNotFound

logger = logging.getLogger(__name__)

# 获取 templates 目录路径
TEMPLATES_DIR = Path(__file__).parent.parent / "templates"

# 维度中文名映射
DIMENSION_NAMES = {
    "medical_quality": "医疗质量",
    "nursing": "护理管理",
    "infection_control": "院感控制",
    "medical_safety": "医疗安全管理",
}


def get_jinja_env() -> Environment:
    """获取配置好的 Jinja2 环境"""
    if not TEMPLATES_DIR.exists():
        raise FileNotFoundError(f"Templates directory not found: {TEMPLATES_DIR}")

    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    return env


def _build_indicators_context(indicators: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    将指标列表构建为 Jinja2 渲染上下文

    Args:
        indicators: 指标列表，每项为 dict，包含 dimension, indicator, value, unit, period, category

    Returns:
        包含所有指标及分类上下文的字典
    """
    # 按维度分组
    by_dimension: Dict[str, List[Dict[str, Any]]] = {}
    for ind in indicators:
        dim = ind.get("dimension", "unknown")
        if dim not in by_dimension:
            by_dimension[dim] = []
        by_dimension[dim].append(ind)

    # 按类别分组
    by_category: Dict[str, List[Dict[str, Any]]] = {}
    for ind in indicators:
        cat = ind.get("category", "unknown")
        if cat not in by_category:
            by_category[cat] = []
        by_category[cat].append(ind)

    # 构建所有指标文本（用于直接渲染）
    all_indicators_text = "\n".join(
        f"- {ind.get('indicator', '')}: {ind.get('value', '')}{ind.get('unit', '')}（{ind.get('period', '')}，{ind.get('category', '')}）"
        for ind in indicators
    )

    # 构建各维度的指标文本
    dimension_texts: Dict[str, str] = {}
    for dim, inds in by_dimension.items():
        dimension_texts[dim] = "\n".join(
            f"- {ind.get('indicator', '')}: {ind.get('value', '')}{ind.get('unit', '')}"
            for ind in inds
        )

    return {
        "indicators": indicators,
        "indicators_by_dimension": by_dimension,
        "indicators_by_category": by_category,
        "all_indicators_text": all_indicators_text,
        "dimension_texts": dimension_texts,
        "dimension_list": list(by_dimension.keys()),
        "total_indicators": len(indicators),
        "dimension_name_map": DIMENSION_NAMES,
    }


def _build_dimension_context(
    indicators: List[Dict[str, Any]],
    dimension: str
) -> Dict[str, Any]:
    """
    构建单个维度的渲染上下文

    Args:
        indicators: 指标列表
        dimension: 维度名称（如 medical_quality, nursing 等）

    Returns:
        包含该维度指标的上下文
    """
    dim_indicators = [ind for ind in indicators if ind.get("dimension") == dimension]

    # 转换为渲染友好的格式
    indicator_lines = []
    for ind in dim_indicators:
        line = f"【{ind.get('indicator', '')}】{ind.get('value', '')}{ind.get('unit', '')}"
        if ind.get("category"):
            line += f"，指标类别：{ind.get('category', '')}"
        indicator_lines.append(line)

    # 按 category 分组
    by_category: Dict[str, List[Dict[str, Any]]] = {}
    for ind in dim_indicators:
        cat = ind.get("category", "unknown")
        if cat not in by_category:
            by_category[cat] = []
        by_category[cat].append(ind)

    return {
        "dimension": dimension,
        "dimension_indicators": dim_indicators,
        "indicator_lines": indicator_lines,
        "indicators_by_category": by_category,
        "indicator_count": len(dim_indicators),
        "period": dim_indicators[0].get("period", "2024年") if dim_indicators else "2024年",
        # 维度中文名映射
        "dimension_name": {
            "medical_quality": "医疗质量",
            "nursing": "护理管理",
            "infection_control": "院感控制",
            "medical_safety": "医疗安全管理",
        }.get(dimension, dimension),
    }


def render_prompt(
    template_name: str,
    indicators: Optional[List[Dict[str, Any]]] = None,
    extra_context: Optional[Dict[str, Any]] = None,
) -> str:
    """
    渲染 Jinja2 prompt 模板并注入指标数据

    Args:
        template_name: 模板文件名（不含路径），如 "medical_quality_prompt.j2"
        indicators: 指标数据列表，每项为 dict
        extra_context: 额外上下文变量

    Returns:
        渲染后的 prompt 字符串

    Raises:
        TemplateNotFound: 模板文件不存在
    """
    env = get_jinja_env()

    try:
        template = env.get_template(template_name)
    except TemplateNotFound:
        logger.error(f"Template not found: {template_name}")
        raise

    # 构建基础上下文
    context: Dict[str, Any] = {
        "period": "2024年度",
    }

    # 添加指标上下文
    if indicators:
        context.update(_build_indicators_context(indicators))

        # 提取维度（从模板名推断或使用第一个指标的维度）
        if "medical_quality" in template_name:
            context.update(_build_dimension_context(indicators, "medical_quality"))
        elif "nursing" in template_name:
            context.update(_build_dimension_context(indicators, "nursing"))
        elif "infection_control" in template_name:
            context.update(_build_dimension_context(indicators, "infection_control"))
        elif "medical_safety" in template_name or "medical安全管理" in template_name:
            context.update(_build_dimension_context(indicators, "medical_safety"))
        elif "multi_dimension" in template_name:
            # 多维度模板：为每个维度添加上下文
            for dim in ["medical_quality", "nursing", "infection_control", "medical_safety"]:
                context[f"{dim}_context"] = _build_dimension_context(indicators, dim)

    # 合并额外上下文
    if extra_context:
        context.update(extra_context)

    rendered = template.render(**context)
    logger.debug(f"Rendered template '{template_name}' with {len(indicators) if indicators else 0} indicators")
    return rendered


def render_dimension_prompt(
    dimension: str,
    indicators: Optional[List[Dict[str, Any]]] = None,
    extra_context: Optional[Dict[str, Any]] = None,
) -> str:
    """
    根据维度名称渲染对应模板的便捷函数

    Args:
        dimension: 维度名称（medical_quality / nursing / infection_control / medical_safety）
        indicators: 指标数据列表
        extra_context: 额外上下文

    Returns:
        渲染后的 prompt 字符串
    """
    template_map = {
        "medical_quality": "medical_quality_prompt.j2",
        "nursing": "nursing_prompt.j2",
        "infection_control": "infection_control_prompt.j2",
        "medical_safety": "medical安全管理_prompt.j2",
        "medical安全管理": "medical安全管理_prompt.j2",
    }

    template_name = template_map.get(dimension)
    if not template_name:
        raise ValueError(f"Unknown dimension: {dimension}. Supported: {list(template_map.keys())}")

    return render_prompt(template_name, indicators, extra_context)


def list_available_templates() -> List[str]:
    """列出所有可用的模板文件"""
    env = get_jinja_env()
    return env.list_templates()


def validate_templates() -> Dict[str, bool]:
    """
    验证所有模板是否可正常加载和渲染

    Returns:
        dict，key 为模板名，value 为是否验证通过
    """
    template_names = [
        "base_prompt.j2",
        "medical_quality_prompt.j2",
        "nursing_prompt.j2",
        "infection_control_prompt.j2",
        "medical安全管理_prompt.j2",
        "multi_dimension_prompt.j2",
    ]

    # 用于验证渲染的最小指标数据（避免模板直接引用空集合导致渲染失败）
    mock_indicators = [
        {"dimension": "medical_quality", "indicator": "平均住院日", "value": "7.2", "unit": "天", "period": "2024年", "category": "效率指标"},
        {"dimension": "nursing", "indicator": "床护比", "value": "1:0.61", "unit": "比值", "period": "2024年", "category": "人力配置"},
        {"dimension": "infection_control", "indicator": "医院感染发生率", "value": "0.85", "unit": "%", "period": "2024年", "category": "院感指标"},
        {"dimension": "medical_safety", "indicator": "药品不良反应报告率", "value": "0.28", "unit": "%", "period": "2024年", "category": "药品安全"},
    ]

    results = {}
    for name in template_names:
        try:
            env = get_jinja_env()
            template = env.get_template(name)
            # 构建完整的渲染上下文（与 render_prompt 保持一致）
            ctx = _build_indicators_context(mock_indicators)
            ctx["period"] = "2024年度"
            # 用最小指标集渲染（验证语法正确且上下文完整）
            template.render(**ctx)
            results[name] = True
            logger.info(f"Template '{name}' validated successfully")
        except Exception as e:
            results[name] = False
            logger.error(f"Template '{name}' validation failed: {e}")

    return results
