"""不一致报告生成器 - 将校验结果生成为可读报告"""
import json
import csv
import io
from dataclasses import dataclass
from typing import List, Dict, Any
from enum import Enum

from .verification_engine import VerificationResult, IndicatorType


class SeverityLevel(Enum):
    """偏差严重程度"""
    SEVERE = "severe"      # 严重偏差 (>10%)
    MILD = "mild"          # 轻微偏差 (1%-10%)
    SUSPICIOUS = "suspicious"  # 可疑偏差 (0-1%)


class IndicatorLevel(Enum):
    """指标级别"""
    CRITICAL = "critical"  # 关键指标
    GENERAL = "general"    # 一般指标


# 关键指标关键词
CRITICAL_KEYWORDS = [
    '死亡率', '感染', '事故', '严重', '危急', '紧急',
    '抢救', '手术并发症', '院内', '住院日', '药占比',
    '平均', '总', '累计', '死亡'
]


def classify_severity(deviation_rate: float) -> SeverityLevel:
    """根据偏差率分类严重程度"""
    if deviation_rate > 0.1:  # >10%
        return SeverityLevel.SEVERE
    elif deviation_rate >= 0.01:  # 1%-10%
        return SeverityLevel.MILD
    else:  # 0-1%
        return SeverityLevel.SUSPICIOUS


def classify_indicator(indicator_name: str) -> IndicatorLevel:
    """根据指标名称分类为关键指标或一般指标"""
    name_lower = indicator_name.lower()
    for keyword in CRITICAL_KEYWORDS:
        if keyword in name_lower:
            return IndicatorLevel.CRITICAL
    return IndicatorLevel.GENERAL


def get_indicator_type_display(indicator_type: IndicatorType) -> str:
    """获取指标类型的可读显示"""
    type_map = {
        IndicatorType.PERCENTAGE: "百分比",
        IndicatorType.PERMILLE: "千分比",
        IndicatorType.ABSOLUTE: "绝对值"
    }
    return type_map.get(indicator_type, "未知")


def format_value(value: float, indicator_type: IndicatorType) -> str:
    """根据指标类型格式化数值显示"""
    if indicator_type == IndicatorType.PERCENTAGE:
        return f"{value:.2f}%"
    elif indicator_type == IndicatorType.PERMILLE:
        return f"{value:.2f}‰"
    else:
        return f"{value:.2f}"


def calculate_statistics(results: List[VerificationResult]) -> Dict[str, Any]:
    """计算校验结果统计信息"""
    if not results:
        return {
            "total": 0,
            "consistent": 0,
            "inconsistent": 0,
            "consistency_rate": 0.0,
            "by_severity": {
                "severe": 0,
                "mild": 0,
                "suspicious": 0
            },
            "by_level": {
                "critical": 0,
                "general": 0
            },
            "by_type": {
                "percentage": 0,
                "permille": 0,
                "absolute": 0
            }
        }

    total = len(results)
    consistent = sum(1 for r in results if r.is_consistent)
    inconsistent = total - consistent
    consistency_rate = consistent / total if total > 0 else 0.0

    by_severity = {"severe": 0, "mild": 0, "suspicious": 0}
    by_level = {"critical": 0, "general": 0}
    by_type = {"percentage": 0, "permille": 0, "absolute": 0}

    for r in results:
        if not r.is_consistent:
            severity = classify_severity(r.deviation_rate)
            by_severity[severity.value] += 1

        level = classify_indicator(r.indicator_name)
        by_level[level.value] += 1

        type_key = r.indicator_type.value
        by_type[type_key] += 1

    return {
        "total": total,
        "consistent": consistent,
        "inconsistent": inconsistent,
        "consistency_rate": consistency_rate,
        "by_severity": by_severity,
        "by_level": by_level,
        "by_type": by_type
    }


def group_results(results: List[VerificationResult]) -> Dict[str, List[VerificationResult]]:
    """按分类组织校验结果"""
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


def generate_text_report(results: List[VerificationResult]) -> str:
    """生成文本格式报告

    Args:
        results: 校验结果列表

    Returns:
        格式化的文本报告
    """
    if not results:
        return "【校验报告】\n\n无校验结果。\n"

    stats = calculate_statistics(results)
    grouped = group_results(results)

    lines = []
    lines.append("=" * 60)
    lines.append("【等级评审材料校验报告】")
    lines.append("=" * 60)
    lines.append("")

    # 统计摘要
    lines.append("【统计摘要】")
    lines.append("-" * 40)
    lines.append(f"  总指标数: {stats['total']}")
    lines.append(f"  一致数量: {stats['consistent']}")
    lines.append(f"  不一致数量: {stats['inconsistent']}")
    lines.append(f"  一致率: {stats['consistency_rate']:.2%}")
    lines.append("")

    # 按严重程度分布
    lines.append("【偏差分布】")
    lines.append("-" * 40)
    lines.append(f"  严重偏差 (>10%): {stats['by_severity']['severe']} 项")
    lines.append(f"  轻微偏差 (1%-10%): {stats['by_severity']['mild']} 项")
    lines.append(f"  可疑偏差 (<1%): {stats['by_severity']['suspicious']} 项")
    lines.append("")

    # 按指标级别分布
    lines.append("【指标级别分布】")
    lines.append("-" * 40)
    lines.append(f"  关键指标: {stats['by_level']['critical']} 项")
    lines.append(f"  一般指标: {stats['by_level']['general']} 项")
    lines.append("")

    # 详细结果
    lines.append("【详细结果】")
    lines.append("=" * 60)

    # 关键指标 - 严重偏差
    if grouped["critical_severe"]:
        lines.append("")
        lines.append("【关键指标 - 严重偏差 (>10%)】")
        lines.append("-" * 40)
        for r in grouped["critical_severe"]:
            lines.append(f"  ✗ {r.indicator_name}")
            lines.append(f"    文本值: {format_value(r.text_value, r.indicator_type)}")
            lines.append(f"    源数据: {format_value(r.source_value, r.indicator_type)}")
            lines.append(f"    偏差率: {r.deviation_rate:.2%}")
            lines.append(f"    文本片段: {r.text_excerpt}")
            lines.append("")

    # 关键指标 - 轻微偏差
    if grouped["critical_mild"]:
        lines.append("")
        lines.append("【关键指标 - 轻微偏差 (1%-10%)】")
        lines.append("-" * 40)
        for r in grouped["critical_mild"]:
            lines.append(f"  ⚠ {r.indicator_name}")
            lines.append(f"    文本值: {format_value(r.text_value, r.indicator_type)}")
            lines.append(f"    源数据: {format_value(r.source_value, r.indicator_type)}")
            lines.append(f"    偏差率: {r.deviation_rate:.2%}")
            lines.append(f"    文本片段: {r.text_excerpt}")
            lines.append("")

    # 关键指标 - 可疑偏差
    if grouped["critical_suspicious"]:
        lines.append("")
        lines.append("【关键指标 - 可疑偏差 (<1%)】")
        lines.append("-" * 40)
        for r in grouped["critical_suspicious"]:
            lines.append(f"  ? {r.indicator_name}")
            lines.append(f"    文本值: {format_value(r.text_value, r.indicator_type)}")
            lines.append(f"    源数据: {format_value(r.source_value, r.indicator_type)}")
            lines.append(f"    偏差率: {r.deviation_rate:.2%}")
            lines.append(f"    文本片段: {r.text_excerpt}")
            lines.append("")

    # 一般指标 - 严重偏差
    if grouped["general_severe"]:
        lines.append("")
        lines.append("【一般指标 - 严重偏差 (>10%)】")
        lines.append("-" * 40)
        for r in grouped["general_severe"]:
            lines.append(f"  ✗ {r.indicator_name}")
            lines.append(f"    文本值: {format_value(r.text_value, r.indicator_type)}")
            lines.append(f"    源数据: {format_value(r.source_value, r.indicator_type)}")
            lines.append(f"    偏差率: {r.deviation_rate:.2%}")
            lines.append(f"    文本片段: {r.text_excerpt}")
            lines.append("")

    # 一般指标 - 轻微偏差
    if grouped["general_mild"]:
        lines.append("")
        lines.append("【一般指标 - 轻微偏差 (1%-10%)】")
        lines.append("-" * 40)
        for r in grouped["general_mild"]:
            lines.append(f"  ⚠ {r.indicator_name}")
            lines.append(f"    文本值: {format_value(r.text_value, r.indicator_type)}")
            lines.append(f"    源数据: {format_value(r.source_value, r.indicator_type)}")
            lines.append(f"    偏差率: {r.deviation_rate:.2%}")
            lines.append(f"    文本片段: {r.text_excerpt}")
            lines.append("")

    # 一般指标 - 可疑偏差
    if grouped["general_suspicious"]:
        lines.append("")
        lines.append("【一般指标 - 可疑偏差 (<1%)】")
        lines.append("-" * 40)
        for r in grouped["general_suspicious"]:
            lines.append(f"  ? {r.indicator_name}")
            lines.append(f"    文本值: {format_value(r.text_value, r.indicator_type)}")
            lines.append(f"    源数据: {format_value(r.source_value, r.indicator_type)}")
            lines.append(f"    偏差率: {r.deviation_rate:.2%}")
            lines.append(f"    文本片段: {r.text_excerpt}")
            lines.append("")

    # 一致的结果（简要显示）
    if grouped["consistent"]:
        lines.append("")
        lines.append(f"【一致的指标】({len(grouped['consistent'])} 项)")
        lines.append("-" * 40)
        for r in grouped["consistent"]:
            lines.append(f"  ✓ {r.indicator_name}: {format_value(r.source_value, r.indicator_type)}")

    lines.append("")
    lines.append("=" * 60)
    lines.append("报告生成完毕")
    lines.append("=" * 60)

    return "\n".join(lines)


def generate_json_report(results: List[VerificationResult]) -> Dict[str, Any]:
    """生成 JSON 格式报告

    Args:
        results: 校验结果列表

    Returns:
        JSON 格式的字典
    """
    stats = calculate_statistics(results)
    grouped = group_results(results)

    # 构建分类结果
    categorized = {}
    for category, items in grouped.items():
        if items:
            categorized[category] = [
                {
                    "indicator_name": r.indicator_name,
                    "text_value": r.text_value,
                    "source_value": r.source_value,
                    "deviation_rate": r.deviation_rate,
                    "is_consistent": r.is_consistent,
                    "text_excerpt": r.text_excerpt,
                    "indicator_type": r.indicator_type.value,
                    "severity": classify_severity(r.deviation_rate).value if not r.is_consistent else None,
                    "level": classify_indicator(r.indicator_name).value
                }
                for r in items
            ]

    return {
        "statistics": stats,
        "categorized_results": categorized,
        "all_results": [
            {
                "indicator_name": r.indicator_name,
                "text_value": r.text_value,
                "source_value": r.source_value,
                "deviation_rate": r.deviation_rate,
                "is_consistent": r.is_consistent,
                "text_excerpt": r.text_excerpt,
                "indicator_type": r.indicator_type.value,
                "severity": classify_severity(r.deviation_rate).value if not r.is_consistent else None,
                "level": classify_indicator(r.indicator_name).value
            }
            for r in results
        ]
    }


def generate_html_report(results: List[VerificationResult]) -> str:
    """生成 HTML 格式报告

    Args:
        results: 校验结果列表

    Returns:
        HTML 格式的报告
    """
    stats = calculate_statistics(results)
    grouped = group_results(results)

    html_parts = []
    html_parts.append("""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>等级评审材料校验报告</title>
    <style>
        body { font-family: "Microsoft YaHei", Arial, sans-serif; margin: 40px; background: #f5f5f5; }
        .container { max-width: 1200px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        h1 { color: #333; border-bottom: 3px solid #4CAF50; padding-bottom: 15px; }
        h2 { color: #555; margin-top: 30px; }
        .summary { display: grid; grid-template-columns: repeat(4, 1fr); gap: 20px; margin: 20px 0; }
        .stat-card { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 20px; border-radius: 8px; text-align: center; }
        .stat-card.success { background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); }
        .stat-card.danger { background: linear-gradient(135deg, #eb3349 0%, #f45c43 100%); }
        .stat-card .number { font-size: 32px; font-weight: bold; }
        .stat-card .label { font-size: 14px; opacity: 0.9; }
        .severity-bar { display: flex; height: 30px; border-radius: 15px; overflow: hidden; margin: 20px 0; }
        .severity-severe { background: #eb3349; }
        .severity-mild { background: #f45c43; }
        .severity-suspicious { background: #f5a623; }
        .severity-consistent { background: #11998e; }
        table { width: 100%; border-collapse: collapse; margin: 20px 0; }
        th, td { padding: 12px; text-align: left; border-bottom: 1px solid #ddd; }
        th { background: #4CAF50; color: white; }
        tr:hover { background: #f5f5f5; }
        .severity-severe-row { background: #ffe6e6; }
        .severity-mild-row { background: #fff3e6; }
        .severity-suspicious-row { background: #fffbe6; }
        .severity-consistent-row { background: #e6ffe6; }
        .icon-severe { color: #eb3349; font-weight: bold; }
        .icon-mild { color: #f45c43; font-weight: bold; }
        .icon-suspicious { color: #f5a623; font-weight: bold; }
        .icon-consistent { color: #11998e; font-weight: bold; }
        .section { margin: 30px 0; }
        .badge { display: inline-block; padding: 4px 8px; border-radius: 4px; font-size: 12px; }
        .badge-critical { background: #ff4757; color: white; }
        .badge-general { background: #7bed9f; color: #333; }
    </style>
</head>
<body>
    <div class="container">
        <h1>🏥 等级评审材料校验报告</h1>
""")

    # 统计摘要卡片
    html_parts.append('        <div class="summary">')
    html_parts.append(f'            <div class="stat-card">')
    html_parts.append(f'                <div class="number">{stats["total"]}</div>')
    html_parts.append(f'                <div class="label">总指标数</div>')
    html_parts.append(f'            </div>')
    html_parts.append(f'            <div class="stat-card success">')
    html_parts.append(f'                <div class="number">{stats["consistent"]}</div>')
    html_parts.append(f'                <div class="label">一致数量</div>')
    html_parts.append(f'            </div>')
    html_parts.append(f'            <div class="stat-card danger">')
    html_parts.append(f'                <div class="number">{stats["inconsistent"]}</div>')
    html_parts.append(f'                <div class="label">不一致数量</div>')
    html_parts.append(f'            </div>')
    html_parts.append(f'            <div class="stat-card">')
    html_parts.append(f'                <div class="number">{stats["consistency_rate"]:.1%}</div>')
    html_parts.append(f'                <div class="label">一致率</div>')
    html_parts.append(f'            </div>')
    html_parts.append('        </div>')

    # 偏差分布柱状图
    total_results = stats["total"] if stats["total"] > 0 else 1
    severe_pct = stats["by_severity"]["severe"] / total_results * 100
    mild_pct = stats["by_severity"]["mild"] / total_results * 100
    suspicious_pct = stats["by_severity"]["suspicious"] / total_results * 100
    consistent_pct = stats["consistent"] / total_results * 100

    html_parts.append('        <div class="section">')
    html_parts.append('            <h2>📊 偏差分布</h2>')
    html_parts.append('            <div class="severity-bar">')
    html_parts.append(f'                <div class="severity-severe" style="width: {severe_pct:.1f}%"></div>')
    html_parts.append(f'                <div class="severity-mild" style="width: {mild_pct:.1f}%"></div>')
    html_parts.append(f'                <div class="severity-suspicious" style="width: {suspicious_pct:.1f}%"></div>')
    html_parts.append(f'                <div class="severity-consistent" style="width: {consistent_pct:.1f}%"></div>')
    html_parts.append('            </div>')
    html_parts.append('            <div style="display:flex; justify-content:space-around; margin-top: 10px;">')
    html_parts.append(f'                <span class="icon-severe">● 严重 {stats["by_severity"]["severe"]} 项</span>')
    html_parts.append(f'                <span class="icon-mild">● 轻微 {stats["by_severity"]["mild"]} 项</span>')
    html_parts.append(f'                <span class="icon-suspicious">● 可疑 {stats["by_severity"]["suspicious"]} 项</span>')
    html_parts.append(f'                <span class="icon-consistent">● 一致 {stats["consistent"]} 项</span>')
    html_parts.append('            </div>')
    html_parts.append('        </div>')

    # 详细结果表格
    def render_result_table(title, items, severity_class):
        if not items:
            return ""
        rows = []
        for r in items:
            icon = {"severe": "✗", "mild": "⚠", "suspicious": "?", "consistent": "✓"}[severity_class]
            icon_class = f"icon-{severity_class}"
            badge_class = "badge-critical" if classify_indicator(r.indicator_name) == IndicatorLevel.CRITICAL else "badge-general"
            badge_text = "关键" if classify_indicator(r.indicator_name) == IndicatorLevel.CRITICAL else "一般"
            rows.append(f"""
        <tr class="{severity_class}-row">
            <td class="{icon_class}">{icon}</td>
            <td>{r.indicator_name} <span class="badge {badge_class}">{badge_text}</span></td>
            <td>{format_value(r.text_value, r.indicator_type)}</td>
            <td>{format_value(r.source_value, r.indicator_type)}</td>
            <td>{r.deviation_rate:.2%}</td>
            <td style="max-width: 300px; overflow: hidden; text-overflow: ellipsis;">{r.text_excerpt}</td>
        </tr>""")
        return f"""
        <div class="section">
            <h2>{title}</h2>
            <table>
                <thead>
                    <tr>
                        <th>状态</th>
                        <th>指标名称</th>
                        <th>文本值</th>
                        <th>源数据</th>
                        <th>偏差率</th>
                        <th>文本片段</th>
                    </tr>
                </thead>
                <tbody>
                    {''.join(rows)}
                </tbody>
            </table>
        </div>"""

    # 按分类输出表格
    html_parts.append(render_result_table("🔴 关键指标 - 严重偏差", grouped["critical_severe"], "severe"))
    html_parts.append(render_result_table("🟠 关键指标 - 轻微偏差", grouped["critical_mild"], "mild"))
    html_parts.append(render_result_table("🟡 关键指标 - 可疑偏差", grouped["critical_suspicious"], "suspicious"))
    html_parts.append(render_result_table("🟠 一般指标 - 严重偏差", grouped["general_severe"], "severe"))
    html_parts.append(render_result_table("🟡 一般指标 - 轻微偏差", grouped["general_mild"], "mild"))
    html_parts.append(render_result_table("⚪ 一般指标 - 可疑偏差", grouped["general_suspicious"], "suspicious"))

    # 一致指标（只显示数量）
    if grouped["consistent"]:
        html_parts.append(f"""
        <div class="section">
            <h2>🟢 一致的指标 ({len(grouped['consistent'])} 项)</h2>
            <p style="color: #666;">所有一致指标验证通过，文本中的数值与源数据相符。</p>
        </div>
        """)

    html_parts.append("""
    </div>
</body>
</html>""")

    return "".join(html_parts)


def generate_csv_report(results: List[VerificationResult]) -> str:
    """生成 CSV 格式报告

    Args:
        results: 校验结果列表

    Returns:
        CSV 格式的字符串
    """
    output = io.StringIO()
    writer = csv.writer(output)

    # 写入表头
    writer.writerow([
        "指标名称",
        "文本值",
        "源数据",
        "偏差率",
        "是否一致",
        "指标类型",
        "严重程度",
        "指标级别",
        "文本片段"
    ])

    # 写入数据
    for r in results:
        severity = classify_severity(r.deviation_rate).value if not r.is_consistent else "consistent"
        level = classify_indicator(r.indicator_name).value

        writer.writerow([
            r.indicator_name,
            format_value(r.text_value, r.indicator_type),
            format_value(r.source_value, r.indicator_type),
            f"{r.deviation_rate:.4f}",
            "是" if r.is_consistent else "否",
            get_indicator_type_display(r.indicator_type),
            severity,
            level,
            r.text_excerpt
        ])

    return output.getvalue()


# 便捷函数
def generate_report(results: List[VerificationResult], format: str = "text") -> Any:
    """生成报告的便捷函数

    Args:
        results: 校验结果列表
        format: 报告格式 ("text", "json", "html", "csv")

    Returns:
        对应格式的报告
    """
    if format == "text":
        return generate_text_report(results)
    elif format == "json":
        return generate_json_report(results)
    elif format == "html":
        return generate_html_report(results)
    elif format == "csv":
        return generate_csv_report(results)
    else:
        raise ValueError(f"Unsupported format: {format}")
