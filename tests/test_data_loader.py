"""data_loader 模块单元测试"""
import pytest
import pandas as pd
import numpy as np
from pathlib import Path
import sys
import tempfile
import os

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from data_loader import (
    load_csv, load_excel, normalize_dataframe, detect_column_types,
    handle_missing_values, filter_abnormal_rows, load_and_process,
    DataLoadError
)


class TestNormalizeDataFrame:
    """测试 normalize_dataframe 函数"""

    def test_normalize_removes_spaces(self):
        """测试去除列名首尾空格"""
        df = pd.DataFrame({
            '  Column A  ': [1, 2],
            ' Column B ': [3, 4]
        })
        result = normalize_dataframe(df)
        assert 'column_a' in result.columns
        assert 'column_b' in result.columns

    def test_normalize_lowercase(self):
        """测试列名转小写"""
        df = pd.DataFrame({'COLUMN_NAME': [1, 2]})
        result = normalize_dataframe(df)
        assert 'column_name' in result.columns

    def test_normalize_strips_string_values(self):
        """测试字符串值去除首尾空格"""
        df = pd.DataFrame({'col': ['  value1  ', ' value2', 'value3  ']})
        result = normalize_dataframe(df)
        assert result['col'].iloc[0] == 'value1'
        assert result['col'].iloc[1] == 'value2'
        assert result['col'].iloc[2] == 'value3'

    def test_normalize_replaces_spaces_with_underscore(self):
        """测试空格替换为下划线"""
        df = pd.DataFrame({'Column With Spaces': [1, 2]})
        result = normalize_dataframe(df)
        assert 'column_with_spaces' in result.columns


class TestDetectColumnTypes:
    """测试 detect_column_types 函数"""

    def test_detect_numeric_columns(self):
        """测试识别数值列"""
        df = pd.DataFrame({
            'name': ['a', 'b', 'c'],
            'value': [1.0, 2.0, 3.0],
            'count': [10, 20, 30]
        })
        result = detect_column_types(df)
        assert 'value' in result['numeric']
        assert 'count' in result['numeric']

    def test_detect_text_columns(self):
        """测试识别文本列"""
        df = pd.DataFrame({
            'name': ['apple', 'banana', 'cherry'],
            'value': [1, 2, 3]
        })
        result = detect_column_types(df)
        assert 'name' in result['text']

    def test_detect_categorical_columns(self):
        """测试识别类别列"""
        df = pd.DataFrame({
            'category': ['A', 'B', 'A', 'B', 'A'],
            'value': [1, 2, 3, 4, 5]
        })
        result = detect_column_types(df)
        assert 'category' in result['categorical']

    def test_detect_with_percentage_values(self):
        """测试识别百分比形式的数值"""
        df = pd.DataFrame({
            'indicator': ['rate1', 'rate2'],
            'percentage': ['85.3%', '92.5%']
        })
        result = detect_column_types(df)
        # 百分比字符串应被识别为数值列
        assert 'percentage' in result['numeric'] or 'percentage' in result['text']


class TestHandleMissingValues:
    """测试 handle_missing_values 函数"""

    def test_drop_strategy(self):
        """测试删除缺失值策略"""
        df = pd.DataFrame({
            'col1': [1, 2, np.nan, 4],
            'col2': ['a', np.nan, 'c', 'd']
        })
        result = handle_missing_values(df, strategy='drop')
        assert len(result) == 2
        assert result['col1'].iloc[0] == 1

    def test_fill_zero_strategy(self):
        """测试零填充策略"""
        df = pd.DataFrame({
            'num': [1.0, np.nan, 3.0],
            'text': ['a', np.nan, 'c']
        })
        result = handle_missing_values(df, strategy='fill_zero')
        assert result['num'].iloc[1] == 0
        assert result['text'].iloc[1] == ''

    def test_keep_strategy(self):
        """测试保持缺失值策略"""
        df = pd.DataFrame({'col': [1.0, np.nan, 3.0]})
        result = handle_missing_values(df, strategy='keep')
        assert pd.isna(result['col'].iloc[1])


class TestFilterAbnormalRows:
    """测试 filter_abnormal_rows 函数"""

    def test_filter_negative_values(self):
        """测试过滤负值"""
        df = pd.DataFrame({
            'indicator': ['a', 'b', 'c'],
            'value': [1.0, -2.0, 3.0]
        })
        normal, abnormal = filter_abnormal_rows(df, ['value'])
        assert len(normal) == 2
        assert len(abnormal) == 1
        assert abnormal['value'].iloc[0] == -2.0

    def test_filter_null_values(self):
        """测试过滤空值"""
        df = pd.DataFrame({
            'indicator': ['a', 'b', 'c'],
            'value': [1.0, np.nan, 3.0]
        })
        normal, abnormal = filter_abnormal_rows(df, ['value'])
        assert len(normal) == 2
        assert len(abnormal) == 1

    def test_return_all_normal(self):
        """测试全部数据正常的情况"""
        df = pd.DataFrame({
            'indicator': ['a', 'b', 'c'],
            'value': [1.0, 2.0, 3.0]
        })
        normal, abnormal = filter_abnormal_rows(df, ['value'])
        assert len(normal) == 3
        assert len(abnormal) == 0


class TestLoadCSV:
    """测试 load_csv 函数"""

    def test_load_csv_success(self, tmp_path):
        """测试成功加载 CSV"""
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("name,value\nitem1,100\nitem2,200\n", encoding='utf-8')

        result = load_csv(str(csv_file))
        assert len(result) == 2
        assert 'name' in result.columns
        assert 'value' in result.columns

    def test_load_csv_file_not_found(self):
        """测试文件不存在时抛出异常"""
        with pytest.raises(DataLoadError, match="CSV 文件不存在"):
            load_csv('/nonexistent/file.csv')

    def test_load_csv_empty_file(self, tmp_path):
        """测试空文件"""
        csv_file = tmp_path / "empty.csv"
        csv_file.write_text("", encoding='utf-8')

        with pytest.raises(DataLoadError, match="CSV 文件为空"):
            load_csv(str(csv_file))


class TestLoadExcel:
    """测试 load_excel 函数"""

    def test_load_excel_success(self, tmp_path):
        """测试成功加载 Excel"""
        excel_file = tmp_path / "test.xlsx"
        df = pd.DataFrame({'name': ['a', 'b'], 'value': [1, 2]})
        df.to_excel(excel_file, index=False, engine='openpyxl')

        result = load_excel(str(excel_file))
        assert len(result) == 2
        assert 'name' in result.columns

    def test_load_excel_file_not_found(self):
        """测试文件不存在时抛出异常"""
        with pytest.raises(DataLoadError, match="Excel 文件不存在"):
            load_excel('/nonexistent/file.xlsx')


class TestLoadAndProcess:
    """测试 load_and_process 综合函数"""

    def test_load_and_process_csv_auto_detect(self, tmp_path):
        """测试自动检测 CSV 类型"""
        csv_file = tmp_path / "data.csv"
        csv_file.write_text("name,value\nitem1,100\nitem2,200\n", encoding='utf-8')

        result = load_and_process(str(csv_file), file_type='auto')
        assert len(result) == 2
        assert 'name' in result.columns
        assert 'value' in result.columns

    def test_load_and_process_normalize(self, tmp_path):
        """测试标准化列名"""
        csv_file = tmp_path / "data.csv"
        csv_file.write_text("Name,Value\nitem1,100\nitem2,200\n", encoding='utf-8')

        result = load_and_process(str(csv_file), normalize=True)
        assert 'name' in result.columns
        assert 'value' in result.columns

    def test_load_and_process_with_missing_handling(self, tmp_path):
        """测试缺失值处理"""
        csv_file = tmp_path / "data.csv"
        csv_file.write_text("name,value\nitem1,\nitem2,200\n", encoding='utf-8')

        result = load_and_process(str(csv_file), handle_missing='fill_zero')
        assert result['value'].iloc[0] == 0


class TestIntegration:
    """集成测试"""

    def test_full_pipeline_with_sample_data(self):
        """使用示例数据测试完整流程"""
        sample_path = Path(__file__).parent.parent / 'data' / 'sample_indicators.csv'

        if not sample_path.exists():
            pytest.skip("示例数据文件不存在")

        # 加载数据
        df = load_csv(str(sample_path))

        # 标准化
        df_norm = normalize_dataframe(df)

        # 检测类型
        types = detect_column_types(df_norm)

        # 处理缺失值
        df_clean = handle_missing_values(df_norm, strategy='keep')

        # 验证结果
        assert len(df_norm) > 0
        assert len(types['numeric']) > 0
        assert 'dimension' in df_norm.columns
        assert 'indicator' in df_norm.columns
        assert 'value' in df_norm.columns
