"""数值校验引擎 - 从生成文本中提取数值并与源数据比对"""
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple, Dict, Any
from enum import Enum


class IndicatorType(Enum):
    """指标类型"""
    PERCENTAGE = "percentage"  # 百分比指标 (0-100 或 0-1)
    PERMILLE = "permille"      # 千分比指标 (0-1000)
    ABSOLUTE = "absolute"      # 绝对值指标 (整数或浮点数)


@dataclass
class VerificationResult:
    """校验结果"""
    indicator_name: str           # 指标名称
    text_value: float             # 从文本中提取的数值
    source_value: float           # 源数据中的数值
    deviation_rate: float         # 偏差率 (百分比)
    is_consistent: bool           # 是否一致
    text_excerpt: str             # 文本片段（用于定位）
    indicator_type: IndicatorType # 指标类型

    def __repr__(self):
        status = "✓" if self.is_consistent else "✗"
        return f"VerificationResult({self.indicator_name}: {self.text_value} vs {self.source_value}, dev={self.deviation_rate:.2%}, {status})"


# 中文数字映射
CHINESE_DIGITS = {
    '〇': 0, '零': 0,
    '一': 1, '二': 2, '两': 2, '三': 3, '四': 4,
    '五': 5, '六': 6, '七': 7, '八': 8, '九': 9,
    '十': 10, '百': 100, '千': 1000, '万': 10000,
    '亿': 100000000
}


def _parse_chinese_integer(chinese_str: str) -> Optional[float]:
    """解析中文整数部分"""
    if not chinese_str:
        return 0.0

    result = 0
    temp = 0
    unit = 1

    for char in reversed(chinese_str):
        if char in CHINESE_DIGITS:
            val = CHINESE_DIGITS[char]
            if val >= 10:
                if val > unit:
                    unit = val
                else:
                    unit *= val
            else:
                temp += val * unit
        elif char.isdigit():
            try:
                result += temp + int(char) * unit
                temp = 0
                unit = 1
            except ValueError:
                return None
        elif char in '.,，、 ':
            continue
        else:
            return None

    result += temp
    # Handle single high-value character case (e.g., "十" -> 10)
    if result == 0 and unit > 1:
        return float(unit)
    return result


def _parse_chinese_decimal(chinese_decimal: str) -> float:
    """解析中文小数部分（点后面的部分）"""
    if not chinese_decimal:
        return 0.0

    decimal_value = 0.0
    unit = 0.1  # 第一位是十分位

    for char in chinese_decimal:  # 正序处理
        if char in CHINESE_DIGITS:
            val = CHINESE_DIGITS[char]
            if val < 10:
                decimal_value += val * unit
                unit *= 0.1  # 下一位是百分位
        elif char.isdigit():
            try:
                decimal_value += int(char) * unit
                unit *= 0.1
            except ValueError:
                return 0.0

    return decimal_value


def chinese_to_arabic(chinese_str: str) -> Optional[float]:
    """将中文数字转换为阿拉伯数字

    Args:
        chinese_str: 中文数字字符串

    Returns:
        转换后的数值，转换失败返回 None
    """
    chinese_str = chinese_str.strip()

    # 处理纯阿拉伯数字
    try:
        return float(chinese_str)
    except ValueError:
        pass

    # 处理单字符中文数字（零一二三四五六七八九）
    if len(chinese_str) == 1 and chinese_str in CHINESE_DIGITS:
        val = CHINESE_DIGITS[chinese_str]
        if val < 10:
            return float(val)

    # 处理单字符中文单位（十百千万亿）
    if len(chinese_str) == 1 and chinese_str in CHINESE_DIGITS:
        val = CHINESE_DIGITS[chinese_str]
        if val >= 10:
            return float(val)

    # 处理纯中文数字（包含十百千万等）
    if not any(c.isdigit() for c in chinese_str):
        # 先检查是否包含十百千万等中文单位
        has_chinese_unit = any(c in CHINESE_DIGITS and CHINESE_DIGITS[c] >= 10 for c in chinese_str)
        if has_chinese_unit:
            # 分割整数部分和小数部分
            for sep in ['点', '.', '。']:
                if sep in chinese_str:
                    parts = chinese_str.split(sep)
                    if len(parts) == 2:
                        integer_part = _parse_chinese_integer(parts[0])
                        decimal_part = _parse_chinese_decimal(parts[1])
                        if integer_part is not None:
                            return integer_part + decimal_part
                    return None

            # 无小数点
            result = _parse_chinese_integer(chinese_str)
            if result is not None and result >= 0:
                return result
            return None

    # 处理混合数字（中文数字 + 阿拉伯数字）
    for sep in ['点', '.', '。']:
        if sep in chinese_str:
            parts = chinese_str.split(sep)
            if len(parts) == 2:
                integer_part = _parse_chinese_integer(parts[0])
                decimal_part = _parse_chinese_decimal(parts[1])
                if integer_part is not None:
                    return integer_part + decimal_part
            return None

    return None


def extract_numbers_from_text(text: str) -> List[Tuple[float, str]]:
    """从文本中提取所有数值（包括中文数字和阿拉伯数字）

    Args:
        text: 输入文本

    Returns:
        List[(数值, 原始文本片段)]
    """
    results = []

    # 阿拉伯数字模式（包括整数、浮点数、负数）
    arabic_pattern = r'-?\d+(?:[.,]\d+)?%?'
    for match in re.finditer(arabic_pattern, text):
        raw = match.group()
        try:
            # 去除末尾的百分号
            if raw.endswith('%'):
                value = float(raw[:-1])
            else:
                value = float(raw.replace(',', '').replace('，', ''))
            results.append((value, match.group()))
        except ValueError:
            continue

    # 中文数字模式 - 匹配连续的中文字符数字序列
    # 然后由 chinese_to_arabic 验证是否有效
    chinese_pattern = r'[零一二两三四五六七八九十百千万亿〇]+'

    for match in re.finditer(chinese_pattern, text):
        raw = match.group()
        # 跳过纯阿拉伯数字（已经在上面处理）
        if raw.isdigit():
            continue
        # 跳过单个零（可能只是强调）
        if raw == '零':
            continue
        # 跳过单个字符，如果它前后都有非数字中文字符（可能是单词的一部分）
        if len(raw) == 1 and raw in '一二两三四五六七八九':
            start = match.start()
            end = match.end()
            # 检查前面是否是中文字符（不是数字字符）
            if start > 0:
                prev_char = text[start - 1]
                # 如果前一个字符是常用汉字部首或偏旁，可能不是数字上下文
                if '\u4e00' <= prev_char <= '\u9fff' and prev_char not in '零一二两三四五六七八九十百千万亿〇零一二三四五六七八九十':
                    continue
            # 检查后面是否是中文字符（不是数字字符）
            if end < len(text):
                next_char = text[end]
                if '\u4e00' <= next_char <= '\u9fff' and next_char not in '零一二两三四五六七八九十百千万亿〇零一二三四五六七八九十':
                    continue
        value = chinese_to_arabic(raw)
        if value is not None and value > 0:
            # 避免重复添加阿拉伯数字匹配
            if not any(abs(value - v) < 0.001 and raw == orig for v, orig in results):
                results.append((value, raw))

    return results


def extract_percentage_from_text(text: str) -> List[Tuple[float, str]]:
    """从文本中提取百分比数值

    Args:
        text: 输入文本

    Returns:
        List[(百分比数值, 原始文本片段)]
    """
    results = []

    # 百分比模式: XX% 或 XX.XX%
    percent_pattern = r'(-?\d+(?:[.,]\d+)?)\s*%'
    for match in re.finditer(percent_pattern, text):
        raw = match.group()
        value_str = match.group(1).replace(',', '').replace('，', '')
        try:
            value = float(value_str)
            results.append((value, match.group()))
        except ValueError:
            continue

    # 千分比模式: XX‰
    permille_pattern = r'(-?\d+(?:[.,]\d+)?)\s*‰'
    for match in re.finditer(permille_pattern, text):
        raw = match.group()
        value_str = match.group(1).replace(',', '').replace('，', '')
        try:
            value = float(value_str)
            results.append((value, match.group()))
        except ValueError:
            continue

    # 中文百分比模式: 百分之XX
    chinese_percent_pattern = r'百分之([零一二两三四五六七八九十百千万亿\d]+(?:点[零一二三四五六七八九\d]+)?)'
    for match in re.finditer(chinese_percent_pattern, text):
        raw = match.group()
        value = chinese_to_arabic(match.group(1))
        if value is not None:
            results.append((value, raw))

    # 比例模式: X分之Y (如 "三分之一点五")
    ratio_pattern = r'([零一二两三四五六七八九十百千万亿\d]+)分之([零一二两三四五六七八九十百千万亿\d.]+)'
    for match in re.finditer(ratio_pattern, text):
        raw = match.group()
        numerator = chinese_to_arabic(match.group(1))
        denominator = chinese_to_arabic(match.group(2))
        if numerator and denominator and denominator != 0:
            value = (denominator / numerator) * 100
            results.append((value, raw))

    return results


def determine_indicator_type(indicator_name: str, value: float) -> IndicatorType:
    """根据指标名称和数值判断指标类型

    Args:
        indicator_name: 指标名称
        value: 数值

    Returns:
        IndicatorType
    """
    name_lower = indicator_name.lower()

    # 明确是绝对值的指标（优先判断）
    if any(kw in name_lower for kw in ['人次', '人数', '例', '台次', '手术量', '床位数', '天数', '时长']):
        return IndicatorType.ABSOLUTE

    # 明确包含"万"或较大数量词的是绝对值
    if '万' in indicator_name:
        return IndicatorType.ABSOLUTE

    # 感染类/院感类指标通常是千分比（优先判断，即使 value <= 1）
    if '感染' in name_lower or '院感' in name_lower:
        return IndicatorType.PERMILLE

    # 明确包含百分比/率的指标
    if any(kw in name_lower for kw in ['率', '比', '占比', '比例', '百分比', '合规率', '达标率', '完成率', '准确率', '合格率', '满意率']):
        if value <= 1:
            return IndicatorType.PERCENTAGE  # 0-1 范围（如 0.35 表示 35%）
        elif value <= 10:
            # 小数值 (1-10)：通常是小数百分比
            return IndicatorType.PERCENTAGE
        elif value <= 100:
            return IndicatorType.PERCENTAGE  # 0-100 范围
        elif value <= 1000:
            return IndicatorType.PERMILLE    # 千分比

    # 根据数值范围推断
    if value <= 1:
        return IndicatorType.PERCENTAGE
    elif value <= 10:
        return IndicatorType.ABSOLUTE
    elif value <= 100:
        return IndicatorType.PERCENTAGE
    elif value <= 1000:
        return IndicatorType.PERMILLE

    return IndicatorType.ABSOLUTE


def normalize_indicator_value(value: float, indicator_type: IndicatorType) -> float:
    """将指标值标准化到统一范围（百分比用0-100表示）

    Args:
        value: 原始值
        indicator_type: 指标类型

    Returns:
        标准化后的值
    """
    if indicator_type == IndicatorType.PERCENTAGE and value <= 1:
        # 百分比类型：0-1范围的值（如0.35表示35%）标准化到0-100
        return value * 100
    elif indicator_type == IndicatorType.PERMILLE and value > 1:
        # 千分比类型：大于1的值（如800表示800‰）标准化到0-1000
        # 注意：0-1范围的值（如0.8表示0.8‰）不需要标准化，直接比较
        return value
    return value


def find_matching_indicator(
    number: float,
    indicators: Dict[str, float],
    tolerance: float = 0.01
) -> Optional[Tuple[str, float, float]]:
    """在源数据指标中查找匹配的指标

    Args:
        number: 从文本提取的数值
        indicators: 源数据指标字典 {指标名: 数值}
        tolerance: 容差（默认1%）

    Returns:
        (匹配的指标名, 匹配值, 偏差率) 或 None
    """
    best_match = None
    best_deviation = float('inf')

    for name, source_value in indicators.items():
        if source_value == 0:
            # 源数据为0时，检查提取值是否也很小（接近0）
            if abs(number) < 0.01:
                deviation = 0
            else:
                continue  # 跳过除以零的情况

        # 计算偏差率
        deviation = abs(number - source_value) / abs(source_value)

        # 如果偏差很大(>10x)，且源数据<=1，可能是百分比匹配
        # 例如: 提取值35，源数据0.35 (药占比35% = 0.35)
        if deviation > 10 and abs(source_value) <= 1:
            # 尝试将提取值当作百分比看待
            # 35% -> 0.35, 5% -> 0.05
            if abs(source_value) <= 1:
                # 如果源数据<=1，认为是小数形式的百分比
                # 尝试比较 35 vs 0.35*100=35
                converted_source = source_value * 100
                deviation_converted = abs(number - converted_source) / abs(converted_source)
                if deviation_converted < deviation:
                    deviation = deviation_converted

        if deviation <= tolerance and deviation < best_deviation:
            best_deviation = deviation
            best_match = (name, source_value, deviation)

    return best_match


def verify_document(
    text: str,
    indicators: Dict[str, float],
    tolerance: float = 0.01
) -> List[VerificationResult]:
    """验证文档文本中的数值与源数据是否一致

    Args:
        text: 生成文档的文本
        indicators: 源数据指标字典 {指标名: 数值}
        tolerance: 容差（默认1%）

    Returns:
        List[VerificationResult] - 校验结果列表
    """
    results = []
    processed_values = set()

    # 预处理：将所有指标值标准化到统一范围（百分比转为0-100）
    normalized_indicators = {}
    indicator_types = {}
    for name, value in indicators.items():
        ind_type = determine_indicator_type(name, value)
        indicator_types[name] = ind_type
        normalized_indicators[name] = normalize_indicator_value(value, ind_type)

    # 提取所有数值
    extracted_numbers = extract_numbers_from_text(text)

    # 也提取百分比
    percentage_numbers = extract_percentage_from_text(text)

    # 合并（百分比优先，因为更精确）
    all_numbers = percentage_numbers + [
        (v, orig) for v, orig in extracted_numbers
        if not any(abs(v - pv) < 0.001 for pv, _ in percentage_numbers)
    ]

    for number, original_text in all_numbers:
        # 跳过过小的数值（可能是年份等）
        if abs(number) < 0.1 and number != 0:
            continue

        # 跳过过大的数值（可能是年份如2024）
        if number > 100000:
            continue

        # 避免重复处理相同的数值
        value_key = round(number, 4)
        if value_key in processed_values:
            continue
        processed_values.add(value_key)

        # 查找匹配的指标（使用标准化后的指标值）
        match = find_matching_indicator(number, normalized_indicators, tolerance)

        # 获取文本片段用于定位
        text_excerpt = _get_text_excerpt(text, original_text)

        if match:
            indicator_name, source_value, deviation = match

            # 获取之前确定的指标类型
            indicator_type = indicator_types[indicator_name]

            # 文本中的数值已经是标准化形式（百分比已转为0-100）
            normalized_text_value = number
            normalized_source_value = source_value

            # 重新计算偏差率（使用标准化后的值）
            if normalized_source_value != 0:
                final_deviation = abs(normalized_text_value - normalized_source_value) / abs(normalized_source_value)
            else:
                final_deviation = 0 if normalized_text_value == 0 else 1

            is_consistent = final_deviation <= tolerance

            results.append(VerificationResult(
                indicator_name=indicator_name,
                text_value=normalized_text_value,
                source_value=normalized_source_value,
                deviation_rate=final_deviation,
                is_consistent=is_consistent,
                text_excerpt=text_excerpt,
                indicator_type=indicator_type
            ))
        else:
            # 没有匹配到指标，但仍然记录这个提取的数值（标记为不一致）
            # 只有当偏差小于50%时才报告（否则认为完全不相关）
            best_match = find_matching_indicator(number, normalized_indicators, float('inf'))
            if best_match:
                indicator_name, source_value, deviation = best_match
                # 只有偏差小于50%才认为可能是该指标的值
                if deviation < 0.5:
                    indicator_type = indicator_types[indicator_name]
                    normalized_source_value = source_value
                    normalized_text_value = number
                    final_deviation = abs(normalized_text_value - normalized_source_value) / abs(normalized_source_value) if normalized_source_value != 0 else 1.0

                    results.append(VerificationResult(
                        indicator_name=indicator_name,
                        text_value=normalized_text_value,
                        source_value=normalized_source_value,
                        deviation_rate=final_deviation,
                        is_consistent=False,  # 非匹配项标记为不一致
                        text_excerpt=text_excerpt,
                        indicator_type=indicator_type
                    ))

    return results


def _get_text_excerpt(text: str, match_text: str, context_chars: int = 30) -> str:
    """获取匹配文本的上下文片段

    Args:
        text: 完整文本
        match_text: 匹配的文本
        context_chars: 上下文字符数

    Returns:
        包含上下文的文本片段
    """
    try:
        index = text.index(match_text)
    except ValueError:
        return match_text[:50] + "..." if len(match_text) > 50 else match_text

    start = max(0, index - context_chars)
    end = min(len(text), index + len(match_text) + context_chars)

    excerpt = text[start:end]
    if start > 0:
        excerpt = "..." + excerpt
    if end < len(text):
        excerpt = excerpt + "..."

    return excerpt


def get_verification_summary(results: List[VerificationResult]) -> Dict[str, Any]:
    """获取校验结果摘要

    Args:
        results: 校验结果列表

    Returns:
        包含统计信息的字典
    """
    if not results:
        return {
            "total": 0,
            "consistent": 0,
            "inconsistent": 0,
            "consistency_rate": 0.0,
            "critical_issues": [],
            "warnings": []
        }

    total = len(results)
    consistent = sum(1 for r in results if r.is_consistent)
    inconsistent = total - consistent
    consistency_rate = consistent / total if total > 0 else 0.0

    critical_issues = []
    warnings = []

    for r in results:
        if not r.is_consistent:
            if r.deviation_rate > 0.1:  # 偏差超过10%为严重问题
                critical_issues.append({
                    "indicator": r.indicator_name,
                    "text_value": r.text_value,
                    "source_value": r.source_value,
                    "deviation": f"{r.deviation_rate:.2%}"
                })
            else:
                warnings.append({
                    "indicator": r.indicator_name,
                    "text_value": r.text_value,
                    "source_value": r.source_value,
                    "deviation": f"{r.deviation_rate:.2%}"
                })

    return {
        "total": total,
        "consistent": consistent,
        "inconsistent": inconsistent,
        "consistency_rate": consistency_rate,
        "critical_issues": critical_issues,
        "warnings": warnings
    }
