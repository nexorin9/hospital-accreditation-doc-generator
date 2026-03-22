"""不一致报告生成器单元测试"""
import pytest
import json
from src.verification_engine import VerificationResult, IndicatorType
from src.report_generator import (
    SeverityLevel,
    IndicatorLevel,
    classify_severity,
    classify_indicator,
    format_value,
    calculate_statistics,
    group_results,
    generate_text_report,
    generate_json_report,
    generate_html_report,
    generate_csv_report,
    generate_report,
    get_indicator_type_display,
    CRITICAL_KEYWORDS
)


# ===== 测试辅助函数 =====

class TestClassifySeverity:
    """偏差严重程度分类测试"""

    def test_severe_over_10_percent(self):
        assert classify_severity(0.15) == SeverityLevel.SEVERE
        assert classify_severity(0.5) == SeverityLevel.SEVERE
        assert classify_severity(1.0) == SeverityLevel.SEVERE

    def test_mild_1_to_10_percent(self):
        assert classify_severity(0.01) == SeverityLevel.MILD
        assert classify_severity(0.05) == SeverityLevel.MILD
        assert classify_severity(0.10) == SeverityLevel.MILD

    def test_suspicious_under_1_percent(self):
        assert classify_severity(0.0) == SeverityLevel.SUSPICIOUS
        assert classify_severity(0.001) == SeverityLevel.SUSPICIOUS
        assert classify_severity(0.0099) == SeverityLevel.SUSPICIOUS


class TestClassifyIndicator:
    """指标级别分类测试"""

    def test_critical_keywords(self):
        critical_names = [
            '死亡率', '医院感染率', '医疗事故', '严重并发症',
            '平均住院日', '药占比', '抢救成功率', '手术并发症率'
        ]
        for name in critical_names:
            assert classify_indicator(name) == IndicatorLevel.CRITICAL, f"Failed for {name}"

    def test_general_indicators(self):
        general_names = [
            '患者满意度', '床位使用率', '等候时间',
            '物资消耗', '设备完好率', '员工培训完成率'
        ]
        for name in general_names:
            assert classify_indicator(name) == IndicatorLevel.GENERAL, f"Failed for {name}"


class TestFormatValue:
    """数值格式化测试"""

    def test_percentage_format(self):
        assert format_value(35.5, IndicatorType.PERCENTAGE) == "35.50%"

    def test_permille_format(self):
        assert format_value(5.5, IndicatorType.PERMILLE) == "5.50‰"

    def test_absolute_format(self):
        assert format_value(1234.0, IndicatorType.ABSOLUTE) == "1234.00"


class TestGetIndicatorTypeDisplay:
    """指标类型显示测试"""

    def test_display_mapping(self):
        assert get_indicator_type_display(IndicatorType.PERCENTAGE) == "百分比"
        assert get_indicator_type_display(IndicatorType.PERMILLE) == "千分比"
        assert get_indicator_type_display(IndicatorType.ABSOLUTE) == "绝对值"


# ===== 测试统计和分组函数 =====

class TestCalculateStatistics:
    """统计计算测试"""

    def test_empty_results(self):
        stats = calculate_statistics([])
        assert stats["total"] == 0
        assert stats["consistent"] == 0
        assert stats["inconsistent"] == 0
        assert stats["consistency_rate"] == 0.0

    def test_all_consistent(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=2.5,
                source_value=2.5,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="死亡率为2.5%",
                indicator_type=IndicatorType.PERCENTAGE
            ),
            VerificationResult(
                indicator_name="患者满意度",
                text_value=95.0,
                source_value=95.0,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="满意度为95%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        stats = calculate_statistics(results)
        assert stats["total"] == 2
        assert stats["consistent"] == 2
        assert stats["inconsistent"] == 0
        assert stats["consistency_rate"] == 1.0

    def test_mixed_results(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=2.5,
                source_value=2.5,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="死亡率为2.5%",
                indicator_type=IndicatorType.PERCENTAGE
            ),
            VerificationResult(
                indicator_name="平均住院日",
                text_value=10.0,
                source_value=8.0,
                deviation_rate=0.25,  # 25% deviation
                is_consistent=False,
                text_excerpt="平均住院日为10天",
                indicator_type=IndicatorType.ABSOLUTE
            )
        ]
        stats = calculate_statistics(results)
        assert stats["total"] == 2
        assert stats["consistent"] == 1
        assert stats["inconsistent"] == 1
        assert stats["consistency_rate"] == 0.5
        assert stats["by_severity"]["severe"] == 1


class TestGroupResults:
    """结果分组测试"""

    def test_empty_results(self):
        grouped = group_results([])
        assert len(grouped["consistent"]) == 0
        assert all(len(v) == 0 for k, v in grouped.items() if k != "consistent")

    def test_grouping_logic(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=3.0,
                source_value=2.5,
                deviation_rate=0.20,  # severe
                is_consistent=False,
                text_excerpt="死亡率为3.0%",
                indicator_type=IndicatorType.PERCENTAGE
            ),
            VerificationResult(
                indicator_name="床位使用率",
                text_value=90.0,
                source_value=89.0,
                deviation_rate=0.011,  # mild
                is_consistent=False,
                text_excerpt="床位使用率为90%",
                indicator_type=IndicatorType.PERCENTAGE
            ),
            VerificationResult(
                indicator_name="患者满意度",
                text_value=95.0,
                source_value=95.0,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="满意度为95%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        grouped = group_results(results)
        assert len(grouped["critical_severe"]) == 1
        assert len(grouped["general_mild"]) == 1
        assert len(grouped["consistent"]) == 1


# ===== 测试报告生成函数 =====

class TestGenerateTextReport:
    """文本报告生成测试"""

    def test_empty_report(self):
        report = generate_text_report([])
        assert "无校验结果" in report

    def test_report_structure(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=3.0,
                source_value=2.5,
                deviation_rate=0.20,
                is_consistent=False,
                text_excerpt="死亡率为3.0%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_text_report(results)
        assert "统计摘要" in report
        assert "详细结果" in report
        assert "死亡率" in report
        assert "20.00%" in report

    def test_severity_classification_in_text(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=3.0,
                source_value=2.5,
                deviation_rate=0.20,
                is_consistent=False,
                text_excerpt="死亡率为3.0%",
                indicator_type=IndicatorType.PERCENTAGE
            ),
            VerificationResult(
                indicator_name="床位使用率",
                text_value=90.5,
                source_value=89.0,
                deviation_rate=0.017,
                is_consistent=False,
                text_excerpt="使用率90.5%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_text_report(results)
        assert "严重偏差" in report
        assert "轻微偏差" in report


class TestGenerateJsonReport:
    """JSON报告生成测试"""

    def test_empty_report(self):
        report = generate_json_report([])
        assert "statistics" in report
        assert report["statistics"]["total"] == 0

    def test_report_structure(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=2.5,
                source_value=2.5,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="死亡率为2.5%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_json_report(results)
        assert "statistics" in report
        assert "categorized_results" in report
        assert "all_results" in report
        assert len(report["all_results"]) == 1

    def test_json_serializable(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=2.5,
                source_value=2.5,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="死亡率为2.5%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_json_report(results)
        # Should not raise
        json_str = json.dumps(report)
        parsed = json.loads(json_str)
        assert parsed["statistics"]["total"] == 1


class TestGenerateHtmlReport:
    """HTML报告生成测试"""

    def test_empty_report(self):
        report = generate_html_report([])
        assert "<!DOCTYPE html>" in report
        assert "等级评审材料校验报告" in report

    def test_report_contains_statistics(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=3.0,
                source_value=2.5,
                deviation_rate=0.20,
                is_consistent=False,
                text_excerpt="死亡率为3.0%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_html_report(results)
        assert "<!DOCTYPE html>" in report
        assert "死亡率" in report
        assert "偏差分布" in report

    def test_html_has_styling(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=2.5,
                source_value=2.5,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="死亡率为2.5%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_html_report(results)
        assert "<style>" in report
        assert ".container" in report


class TestGenerateCsvReport:
    """CSV报告生成测试"""

    def test_empty_report(self):
        report = generate_csv_report([])
        lines = report.strip().split("\n")
        assert len(lines) == 1  # Only header
        assert "指标名称" in lines[0]

    def test_report_structure(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=2.5,
                source_value=2.5,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="死亡率为2.5%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_csv_report(results)
        lines = report.strip().split("\n")
        assert len(lines) == 2  # Header + 1 data row
        assert "死亡率" in lines[1]
        assert "是" in lines[1]  # is_consistent

    def test_csv_can_be_parsed(self):
        import csv
        import io
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=2.5,
                source_value=2.5,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="死亡率为2.5%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_csv_report(results)
        reader = csv.DictReader(io.StringIO(report))
        rows = list(reader)
        assert len(rows) == 1
        assert rows[0]["指标名称"] == "死亡率"


class TestGenerateReportConvenienceFunction:
    """便捷报告生成函数测试"""

    def test_text_format(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=2.5,
                source_value=2.5,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="死亡率为2.5%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_report(results, "text")
        assert isinstance(report, str)
        assert "统计摘要" in report

    def test_json_format(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=2.5,
                source_value=2.5,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="死亡率为2.5%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_report(results, "json")
        assert isinstance(report, dict)

    def test_html_format(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=2.5,
                source_value=2.5,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="死亡率为2.5%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_report(results, "html")
        assert isinstance(report, str)
        assert "<!DOCTYPE html>" in report

    def test_csv_format(self):
        results = [
            VerificationResult(
                indicator_name="死亡率",
                text_value=2.5,
                source_value=2.5,
                deviation_rate=0.0,
                is_consistent=True,
                text_excerpt="死亡率为2.5%",
                indicator_type=IndicatorType.PERCENTAGE
            )
        ]
        report = generate_report(results, "csv")
        assert isinstance(report, str)
        assert "指标名称" in report

    def test_unsupported_format(self):
        results = []
        with pytest.raises(ValueError, match="Unsupported format"):
            generate_report(results, "xml")


# ===== 测试边界情况 =====

class TestEdgeCases:
    """边界情况测试"""

    def test_all_severity_levels(self):
        results = [
            VerificationResult(
                indicator_name="指标1",
                text_value=15.0,
                source_value=10.0,
                deviation_rate=0.50,
                is_consistent=False,
                text_excerpt="文本",
                indicator_type=IndicatorType.ABSOLUTE
            ),
            VerificationResult(
                indicator_name="指标2",
                text_value=10.5,
                source_value=10.0,
                deviation_rate=0.05,
                is_consistent=False,
                text_excerpt="文本",
                indicator_type=IndicatorType.ABSOLUTE
            ),
            VerificationResult(
                indicator_name="指标3",
                text_value=10.05,
                source_value=10.0,
                deviation_rate=0.005,
                is_consistent=False,
                text_excerpt="文本",
                indicator_type=IndicatorType.ABSOLUTE
            )
        ]
        stats = calculate_statistics(results)
        assert stats["by_severity"]["severe"] == 1
        assert stats["by_severity"]["mild"] == 1
        assert stats["by_severity"]["suspicious"] == 1

    def test_mixed_indicator_types(self):
        results = [
            VerificationResult(
                indicator_name="感染率",
                text_value=5.0,
                source_value=4.5,
                deviation_rate=0.11,
                is_consistent=False,
                text_excerpt="感染率5.0‰",
                indicator_type=IndicatorType.PERMILLE
            ),
            VerificationResult(
                indicator_name="手术量",
                text_value=1050.0,
                source_value=1000.0,
                deviation_rate=0.05,
                is_consistent=False,
                text_excerpt="手术量1050台",
                indicator_type=IndicatorType.ABSOLUTE
            )
        ]
        report_text = generate_text_report(results)
        # Text values are formatted with ‰ and without unit suffix
        assert "5.00‰" in report_text
        assert "1050.00" in report_text

    def test_large_dataset(self):
        results = [
            VerificationResult(
                indicator_name=f"指标{i}",
                text_value=10.0 + i * 0.1,
                source_value=10.0,
                deviation_rate=0.001 * i,
                is_consistent=(i % 2 == 0),
                text_excerpt=f"指标{i}的文本",
                indicator_type=IndicatorType.PERCENTAGE
            )
            for i in range(100)
        ]
        stats = calculate_statistics(results)
        assert stats["total"] == 100
        assert stats["consistent"] == 50
        assert stats["inconsistent"] == 50
