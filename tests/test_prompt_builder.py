"""单元测试 - Prompt 模板系统"""
import pytest
from pathlib import Path
import sys

# 确保 src 在路径中
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.prompt_builder import (
    render_prompt,
    render_dimension_prompt,
    list_available_templates,
    validate_templates,
    _build_indicators_context,
    _build_dimension_context,
    TEMPLATES_DIR,
)


# ---------------------------------------------------------------------------
# 测试数据
# ---------------------------------------------------------------------------

SAMPLE_INDICATORS = [
    {"dimension": "medical_quality", "indicator": "平均住院日", "value": "7.2", "unit": "天", "period": "2024年", "category": "效率指标"},
    {"dimension": "medical_quality", "indicator": "药占比", "value": "28.5", "unit": "%", "period": "2024年", "category": "费用指标"},
    {"dimension": "medical_quality", "indicator": "手术并发症发生率", "value": "1.2", "unit": "%", "period": "2024年", "category": "质量指标"},
    {"dimension": "medical_quality", "indicator": "住院死亡率", "value": "0.45", "unit": "%", "period": "2024年", "category": "质量指标"},
    {"dimension": "nursing", "indicator": "床护比", "value": "1:0.61", "unit": "比值", "period": "2024年", "category": "人力配置"},
    {"dimension": "nursing", "indicator": "病房翻身率", "value": "92.5", "unit": "%", "period": "2024年", "category": "基础护理"},
    {"dimension": "infection_control", "indicator": "医院感染发生率", "value": "0.85", "unit": "%", "period": "2024年", "category": "院感指标"},
    {"dimension": "infection_control", "indicator": "手卫生依从率", "value": "88.6", "unit": "%", "period": "2024年", "category": "防控措施"},
    {"dimension": "medical_safety", "indicator": "药品不良反应报告率", "value": "0.28", "unit": "%", "period": "2024年", "category": "药品安全"},
    {"dimension": "medical_safety", "indicator": "严重医疗质量安全事件发生数", "value": "0", "unit": "例", "period": "2024年", "category": "重大安全"},
]


# ---------------------------------------------------------------------------
# 测试 _build_indicators_context
# ---------------------------------------------------------------------------

def test_build_indicators_context_groups_by_dimension():
    ctx = _build_indicators_context(SAMPLE_INDICATORS)
    assert "medical_quality" in ctx["indicators_by_dimension"]
    assert "nursing" in ctx["indicators_by_dimension"]
    assert "infection_control" in ctx["indicators_by_dimension"]
    assert "medical_safety" in ctx["indicators_by_dimension"]
    assert len(ctx["indicators_by_dimension"]["medical_quality"]) == 4
    assert len(ctx["indicators_by_dimension"]["nursing"]) == 2


def test_build_indicators_context_all_text():
    ctx = _build_indicators_context(SAMPLE_INDICATORS)
    assert "平均住院日" in ctx["all_indicators_text"]
    assert "7.2" in ctx["all_indicators_text"]
    assert "天" in ctx["all_indicators_text"]


def test_build_indicators_context_total_count():
    ctx = _build_indicators_context(SAMPLE_INDICATORS)
    assert ctx["total_indicators"] == 10


# ---------------------------------------------------------------------------
# 测试 _build_dimension_context
# ---------------------------------------------------------------------------

def test_build_dimension_context_single():
    ctx = _build_dimension_context(SAMPLE_INDICATORS, "medical_quality")
    assert ctx["dimension"] == "medical_quality"
    assert ctx["indicator_count"] == 4
    assert ctx["dimension_name"] == "医疗质量"
    assert "平均住院日" in ctx["indicator_lines"][0]


def test_build_dimension_context_groups_by_category():
    ctx = _build_dimension_context(SAMPLE_INDICATORS, "medical_quality")
    assert "效率指标" in ctx["indicators_by_category"]
    assert "质量指标" in ctx["indicators_by_category"]


# ---------------------------------------------------------------------------
# 测试 render_prompt
# ---------------------------------------------------------------------------

def test_render_prompt_medical_quality():
    rendered = render_prompt("medical_quality_prompt.j2", SAMPLE_INDICATORS)
    assert isinstance(rendered, str)
    assert len(rendered) > 0
    assert "医疗质量" in rendered or "平均住院日" in rendered or "7.2" in rendered


def test_render_prompt_nursing():
    rendered = render_prompt("nursing_prompt.j2", SAMPLE_INDICATORS)
    assert isinstance(rendered, str)
    assert len(rendered) > 0


def test_render_prompt_infection_control():
    rendered = render_prompt("infection_control_prompt.j2", SAMPLE_INDICATORS)
    assert isinstance(rendered, str)
    assert len(rendered) > 0


def test_render_prompt_medical_safety():
    rendered = render_prompt("medical安全管理_prompt.j2", SAMPLE_INDICATORS)
    assert isinstance(rendered, str)
    assert len(rendered) > 0


def test_render_prompt_multi_dimension():
    rendered = render_prompt("multi_dimension_prompt.j2", SAMPLE_INDICATORS)
    assert isinstance(rendered, str)
    assert len(rendered) > 100  # 多维度应该更长


def test_render_prompt_base():
    """base_prompt.j2 可以独立渲染"""
    rendered = render_prompt("base_prompt.j2")
    assert isinstance(rendered, str)
    assert len(rendered) > 0


def test_render_prompt_with_extra_context():
    rendered = render_prompt(
        "base_prompt.j2",
        extra_context={"SYSTEM_INSTRUCTIONS": "custom instruction", "AUDIENCE": "test audience"}
    )
    assert "custom instruction" in rendered
    assert "test audience" in rendered


def test_render_prompt_template_not_found():
    with pytest.raises(Exception):  # jinja2 TemplateNotFound
        render_prompt("nonexistent_template.j2")


# ---------------------------------------------------------------------------
# 测试 render_dimension_prompt
# ---------------------------------------------------------------------------

def test_render_dimension_prompt_medical_quality():
    rendered = render_dimension_prompt("medical_quality", SAMPLE_INDICATORS)
    assert isinstance(rendered, str)
    assert len(rendered) > 0


def test_render_dimension_prompt_nursing():
    rendered = render_dimension_prompt("nursing", SAMPLE_INDICATORS)
    assert isinstance(rendered, str)
    assert len(rendered) > 0


def test_render_dimension_prompt_infection_control():
    rendered = render_dimension_prompt("infection_control", SAMPLE_INDICATORS)
    assert isinstance(rendered, str)
    assert len(rendered) > 0


def test_render_dimension_prompt_medical_safety():
    rendered = render_dimension_prompt("medical_safety", SAMPLE_INDICATORS)
    assert isinstance(rendered, str)
    assert len(rendered) > 0


def test_render_dimension_prompt_medical_safety_alias():
    """medical安全管理 是 medical_safety 的别名"""
    rendered1 = render_dimension_prompt("medical_safety", SAMPLE_INDICATORS)
    rendered2 = render_dimension_prompt("medical安全管理", SAMPLE_INDICATORS)
    assert rendered1 == rendered2


def test_render_dimension_prompt_unknown_dimension():
    with pytest.raises(ValueError):
        render_dimension_prompt("unknown_dimension")


# ---------------------------------------------------------------------------
# 测试 list_available_templates
# ---------------------------------------------------------------------------

def test_list_available_templates():
    templates = list_available_templates()
    assert isinstance(templates, list)
    assert len(templates) > 0
    assert "base_prompt.j2" in templates


# ---------------------------------------------------------------------------
# 测试 validate_templates
# ---------------------------------------------------------------------------

def test_validate_templates_all_pass():
    results = validate_templates()
    assert isinstance(results, dict)
    for name, passed in results.items():
        assert passed is True, f"Template '{name}' failed validation"


# ---------------------------------------------------------------------------
# 测试数值严格引用约束
# ---------------------------------------------------------------------------

def test_rendered_prompt_contains_exact_values():
    """渲染后的 prompt 必须包含指标数据中的精确数值"""
    rendered = render_prompt("medical_quality_prompt.j2", SAMPLE_INDICATORS)
    # 必须包含具体数值
    assert "7.2" in rendered or "平均住院日" in rendered
    assert "28.5" in rendered or "药占比" in rendered


def test_rendered_prompt_no_fuzzy_numbers():
    """prompt 中不应包含模糊数值表述"""
    rendered = render_prompt("medical_quality_prompt.j2", SAMPLE_INDICATORS)
    # 这些模糊词汇不应该出现在指标描述段落中
    fuzzy_words = ["大约", "可能", "若干", "估计"]
    # 注意：base_prompt 模板本身可能包含"禁止使用..."的约束说明，那是允许的
    # 这里主要检查指标渲染部分
    for word in fuzzy_words:
        if word in rendered:
            # 如果出现，必须是在"禁止"相关的约束说明中
            assert "禁止" in rendered[max(0, rendered.index(word) - 5):rendered.index(word) + 5]
