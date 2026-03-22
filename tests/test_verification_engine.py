"""数值校验引擎单元测试"""
import pytest
from src.verification_engine import (
    VerificationResult,
    IndicatorType,
    extract_numbers_from_text,
    extract_percentage_from_text,
    chinese_to_arabic,
    determine_indicator_type,
    find_matching_indicator,
    verify_document,
    get_verification_summary,
    normalize_indicator_value
)


class TestChineseToArabic:
    """中文数字转换测试"""

    def test_arabic_numbers(self):
        assert chinese_to_arabic("123") == 123.0
        assert chinese_to_arabic("456.78") == 456.78
        assert chinese_to_arabic("-99") == -99.0

    def test_simple_chinese(self):
        assert chinese_to_arabic("一") == 1.0
        assert chinese_to_arabic("十") == 10.0
        assert chinese_to_arabic("一百") == 100.0
        assert chinese_to_arabic("一千") == 1000.0

    def test_chinese_with_decimal(self):
        assert chinese_to_arabic("三点一四") == 3.14
        assert chinese_to_arabic("十点五") == 10.5

    def test_mixed_chinese(self):
        assert chinese_to_arabic("三百二十") == 320.0
        assert chinese_to_arabic("五千四百二十三") == 5423.0
        assert chinese_to_arabic("一万二千三百四十五") == 12345.0

    def test_invalid_input(self):
        assert chinese_to_arabic("") is None
        assert chinese_to_arabic("abc") is None


class TestExtractNumbersFromText:
    """数值提取测试"""

    def test_arabic_integers(self):
        text = "共有123例患者，手术量456台"
        results = extract_numbers_from_text(text)
        values = [v for v, _ in results]
        assert 123.0 in values
        assert 456.0 in values

    def test_arabic_decimals(self):
        text = "平均住院日为7.5天，药占比0.35"
        results = extract_numbers_from_text(text)
        values = [v for v, _ in results]
        assert 7.5 in values
        assert 0.35 in values

    def test_chinese_numbers(self):
        text = "共计三千二百五十例，手术一千台"
        results = extract_numbers_from_text(text)
        values = [v for v, _ in results]
        assert 3250.0 in values
        assert 1000.0 in values

    def test_negative_numbers(self):
        text = "偏差率为-5%，下降三个百分点"
        results = extract_numbers_from_text(text)
        values = [v for v, _ in results]
        assert -5.0 in values

    def test_no_numbers(self):
        text = "这是一段没有数字的文本"
        results = extract_numbers_from_text(text)
        assert len(results) == 0


class TestExtractPercentageFromText:
    """百分比提取测试"""

    def test_arabic_percentage(self):
        text = "达标率为85.5%，准确率92%"
        results = extract_percentage_from_text(text)
        values = [v for v, _ in results]
        assert 85.5 in values
        assert 92.0 in values

    def test_chinese_percentage(self):
        text = "合格率为百分之九十五"
        results = extract_percentage_from_text(text)
        values = [v for v, _ in results]
        assert 95.0 in values

    def test_permille(self):
        text = "感染发生率为5‰"
        results = extract_percentage_from_text(text)
        values = [v for v, _ in results]
        assert 5.0 in values


class TestDetermineIndicatorType:
    """指标类型判断测试"""

    def test_percentage_indicators(self):
        assert determine_indicator_type("药占比", 0.35) == IndicatorType.PERCENTAGE
        assert determine_indicator_type("手术并发症发生率", 2.5) == IndicatorType.PERCENTAGE
        assert determine_indicator_type("床位使用率", 95.0) == IndicatorType.PERCENTAGE

    def test_absolute_indicators(self):
        assert determine_indicator_type("手术量", 1500) == IndicatorType.ABSOLUTE
        assert determine_indicator_type("出院人数", 5000) == IndicatorType.ABSOLUTE
        assert determine_indicator_type("床位数", 800) == IndicatorType.ABSOLUTE

    def test_permille_indicators(self):
        assert determine_indicator_type("院感发生率", 5) == IndicatorType.PERMILLE
        assert determine_indicator_type("导尿管感染率", 2) == IndicatorType.PERMILLE


class TestNormalizeIndicatorValue:
    """指标值标准化测试"""

    def test_small_percentage(self):
        # 0.35 -> 35%
        result = normalize_indicator_value(0.35, IndicatorType.PERCENTAGE)
        assert result == 35.0

    def test_already_percentage(self):
        # 85.5 -> 85.5
        result = normalize_indicator_value(85.5, IndicatorType.PERCENTAGE)
        assert result == 85.5

    def test_absolute_value(self):
        result = normalize_indicator_value(1500, IndicatorType.ABSOLUTE)
        assert result == 1500


class TestFindMatchingIndicator:
    """指标匹配测试"""

    def test_exact_match(self):
        indicators = {
            "平均住院日": 7.5,
            "药占比": 0.35,
            "手术量": 1500
        }
        match = find_matching_indicator(7.5, indicators)
        assert match is not None
        assert match[0] == "平均住院日"
        assert match[1] == 7.5

    def test_close_match_within_tolerance(self):
        indicators = {
            "药占比": 0.35,
            "手术并发症率": 2.5
        }
        # 2.52 vs 2.5 = 0.8% deviation, within 1% tolerance
        match = find_matching_indicator(2.52, indicators, tolerance=0.01)
        assert match is not None
        assert match[0] == "手术并发症率"

    def test_no_match_outside_tolerance(self):
        indicators = {
            "药占比": 0.35,
            "手术量": 1500
        }
        # 7.5 vs 1500 = 99.5% deviation, outside 1% tolerance
        match = find_matching_indicator(7.5, indicators, tolerance=0.01)
        assert match is None

    def test_percentage_match(self):
        indicators = {
            "药占比": 0.35,
            "平均住院日": 7.5
        }
        # 35% should match 0.35 (药占比)
        match = find_matching_indicator(35, indicators, tolerance=0.01)
        assert match is not None
        assert match[0] == "药占比"


class TestVerifyDocument:
    """文档校验测试"""

    def test_verify_consistent_document(self):
        indicators = {
            "平均住院日": 7.5,
            "药占比": 35.0,
            "手术量": 1500
        }
        text = "本月平均住院日为7.5天，药占比为35%，手术量达1500台。"

        results = verify_document(text, indicators, tolerance=0.01)

        # 找到所有匹配项
        result_dict = {r.indicator_name: r for r in results}

        assert "平均住院日" in result_dict
        assert result_dict["平均住院日"].is_consistent

        assert "药占比" in result_dict
        assert result_dict["药占比"].is_consistent

        assert "手术量" in result_dict
        assert result_dict["手术量"].is_consistent

    def test_verify_inconsistent_document(self):
        indicators = {
            "平均住院日": 7.5,
            "药占比": 35.0
        }
        # 文档中说8.5天，但实际是7.5天
        text = "本月平均住院日为8.5天，药占比为35%。"

        results = verify_document(text, indicators, tolerance=0.01)

        result_dict = {r.indicator_name: r for r in results}

        assert "平均住院日" in result_dict
        # 偏差 = |8.5 - 7.5| / 7.5 = 13.3%, 超过1%容差
        assert not result_dict["平均住院日"].is_consistent
        assert result_dict["平均住院日"].deviation_rate > 0.1

    def test_verify_with_percentage_notation(self):
        indicators = {
            "药占比": 35.0
        }
        # 文档用百分比形式，但源数据是35
        text = "本月药占比为35%。"

        results = verify_document(text, indicators, tolerance=0.01)

        result_dict = {r.indicator_name: r for r in results}
        assert "药占比" in result_dict
        assert result_dict["药占比"].is_consistent

    def test_verify_with_chinese_numbers(self):
        indicators = {
            "手术量": 3250,
            "出院人数": 5000
        }
        text = "本月手术量达三千二百五十例，出院人数为五千人。"

        results = verify_document(text, indicators, tolerance=0.01)

        result_dict = {r.indicator_name: r for r in results}

        assert "手术量" in result_dict
        assert result_dict["手术量"].is_consistent

        assert "出院人数" in result_dict
        assert result_dict["出院人数"].is_consistent

    def test_verify_empty_text(self):
        indicators = {"平均住院日": 7.5}
        results = verify_document("", indicators)
        assert len(results) == 0

    def test_verify_no_matching_indicators(self):
        indicators = {
            "床位数": 800
        }
        text = "本月手术量为1500台。"
        results = verify_document(text, indicators, tolerance=0.01)
        assert len(results) == 0


class TestGetVerificationSummary:
    """校验摘要测试"""

    def test_summary_all_consistent(self):
        results = [
            VerificationResult("A", 10.0, 10.0, 0.0, True, "", IndicatorType.ABSOLUTE),
            VerificationResult("B", 20.0, 20.0, 0.0, True, "", IndicatorType.ABSOLUTE),
        ]
        summary = get_verification_summary(results)

        assert summary["total"] == 2
        assert summary["consistent"] == 2
        assert summary["inconsistent"] == 0
        assert summary["consistency_rate"] == 1.0
        assert len(summary["critical_issues"]) == 0
        assert len(summary["warnings"]) == 0

    def test_summary_with_critical_issues(self):
        results = [
            VerificationResult("A", 15.0, 10.0, 0.5, False, "", IndicatorType.ABSOLUTE),  # 50% deviation
            VerificationResult("B", 20.0, 20.0, 0.0, True, "", IndicatorType.ABSOLUTE),
        ]
        summary = get_verification_summary(results)

        assert summary["total"] == 2
        assert summary["consistent"] == 1
        assert summary["inconsistent"] == 1
        assert len(summary["critical_issues"]) == 1
        assert len(summary["warnings"]) == 0

    def test_summary_with_warnings(self):
        results = [
            VerificationResult("A", 10.5, 10.0, 0.05, False, "", IndicatorType.ABSOLUTE),  # 5% deviation
            VerificationResult("B", 20.0, 20.0, 0.0, True, "", IndicatorType.ABSOLUTE),
        ]
        summary = get_verification_summary(results)

        assert len(summary["critical_issues"]) == 0
        assert len(summary["warnings"]) == 1

    def test_empty_results(self):
        summary = get_verification_summary([])

        assert summary["total"] == 0
        assert summary["consistency_rate"] == 0.0
        assert len(summary["critical_issues"]) == 0
        assert len(summary["warnings"]) == 0
