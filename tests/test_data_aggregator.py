"""指标数据缓存和聚合模块单元测试"""
import json
import os
import tempfile
from pathlib import Path

import pandas as pd
import pytest

from src.data_aggregator import (
    AggregatorError,
    IndicatorCache,
    aggregate_from_sources,
    export_to_csv,
    export_to_json,
    load_indicator_dict,
)


class TestIndicatorCache:
    """IndicatorCache 单元测试"""

    def test_init_empty(self):
        """测试空初始化"""
        cache = IndicatorCache()
        assert cache.size() == 0
        assert cache.list_indicators() == []

    def test_set_and_get(self):
        """测试设置和获取指标"""
        cache = IndicatorCache()
        cache.set('平均住院日', 7.5, 'test_source')
        assert cache.get('平均住院日') == 7.5
        assert cache.get_source('平均住院日') == 'test_source'

    def test_get_default(self):
        """测试获取不存在的指标返回默认值"""
        cache = IndicatorCache()
        assert cache.get('不存在', 'default_value') == 'default_value'
        assert cache.get('不存在') is None

    def test_delete(self):
        """测试删除指标"""
        cache = IndicatorCache()
        cache.set('test', 123)
        assert cache.delete('test') is True
        assert cache.get('test') is None
        assert cache.delete('test') is False  # 再次删除返回 False

    def test_list_indicators(self):
        """测试列出所有指标"""
        cache = IndicatorCache()
        cache.set('a', 1)
        cache.set('b', 2)
        cache.set('c', 3)
        indicators = cache.list_indicators()
        assert set(indicators) == {'a', 'b', 'c'}

    def test_list_with_metadata(self):
        """测试列出指标及其元数据"""
        cache = IndicatorCache()
        cache.set('指标1', 100, 'src1')
        cache.set('指标2', 200, 'src2')
        metadata = cache.list_with_metadata()

        assert len(metadata) == 2
        name_map = {m['name']: m for m in metadata}
        assert name_map['指标1']['value'] == 100
        assert name_map['指标1']['source'] == 'src1'
        assert name_map['指标2']['value'] == 200
        assert name_map['指标2']['source'] == 'src2'

    def test_clear(self):
        """测试清空缓存"""
        cache = IndicatorCache()
        cache.set('a', 1)
        cache.set('b', 2)
        cache.clear()
        assert cache.size() == 0

    def test_persist_and_load(self):
        """测试 JSON 文件持久化和加载"""
        with tempfile.TemporaryDirectory() as tmpdir:
            persist_path = os.path.join(tmpdir, 'cache.json')
            cache = IndicatorCache(persist_path=persist_path)

            cache.set('平均住院日', 8.5, 'his_system')
            cache.set('药占比', 0.32)
            cache.persist()

            # 重新创建 cache 实例并验证加载
            cache2 = IndicatorCache(persist_path=persist_path)
            assert cache2.get('平均住院日') == 8.5
            assert cache2.get('药占比') == 0.32
            assert cache2.get_source('平均住院日') == 'his_system'

    def test_persist_auto_load_on_init(self):
        """测试初始化时自动从文件加载"""
        with tempfile.TemporaryDirectory() as tmpdir:
            persist_path = os.path.join(tmpdir, 'cache.json')

            # 先写入文件
            data = {
                'indicators': {'指标A': 123, '指标B': 456},
                'sources': {'指标A': 'src_a'}
            }
            with open(persist_path, 'w', encoding='utf-8') as f:
                json.dump(data, f)

            # 用已有文件路径初始化
            cache = IndicatorCache(persist_path=persist_path)
            assert cache.get('指标A') == 123
            assert cache.get('指标B') == 456
            assert cache.get_source('指标A') == 'src_a'


class TestAggregateFromSources:
    """aggregate_from_sources 单元测试"""

    def test_aggregate_from_dict(self):
        """测试从字典聚合"""
        configs = [
            {'source_type': 'dict', 'source': {'平均住院日': 8.5, '药占比': 0.32}, 'name': 'source1'},
            {'source_type': 'dict', 'source': {'床护比': 0.45}, 'name': 'source2'},
        ]
        cache = aggregate_from_sources(configs)

        assert cache.get('平均住院日') == 8.5
        assert cache.get('药占比') == 0.32
        assert cache.get('床护比') == 0.45
        assert cache.get_source('平均住院日') == 'source1'

    def test_aggregate_from_csv(self):
        """测试从 CSV 文件聚合"""
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, 'indicators.csv')
            df = pd.DataFrame({
                '指标名称': ['平均住院日', '药占比'],
                '指标值': [7.5, 0.30]
            })
            df.to_csv(csv_path, index=False, encoding='utf-8')

            configs = [
                {'source_type': 'csv', 'source': csv_path, 'name': 'csv_source'}
            ]
            cache = aggregate_from_sources(configs)

            assert cache.get('指标名称') == '平均住院日'  # 第一行第一列的值
            assert cache.get('指标值') == 7.5

    def test_aggregate_from_dataframe(self):
        """测试从 DataFrame 聚合"""
        df = pd.DataFrame({
            '科室': ['内科', '外科'],
            '平均住院日': [8.5, 7.2],
            '药占比': [0.32, 0.28]
        })

        configs = [
            {'source_type': 'dataframe', 'source': df, 'name': 'df_source', 'normalize': True}
        ]
        cache = aggregate_from_sources(configs)

        assert cache.get('科室') == '内科'
        assert cache.get('平均住院日') == 8.5
        assert cache.get('药占比') == 0.32

    def test_aggregate_deduplication(self):
        """测试同名指标去重（保留第一个）"""
        configs = [
            {'source_type': 'dict', 'source': {'共同指标': 100}, 'name': 'source1'},
            {'source_type': 'dict', 'source': {'共同指标': 200}, 'name': 'source2'},
        ]
        cache = aggregate_from_sources(configs)

        # 应该保留第一个值
        assert cache.get('共同指标') == 100
        assert cache.get_source('共同指标') == 'source1'

    def test_aggregate_invalid_source_type(self):
        """测试无效的数据源类型"""
        configs = [
            {'source_type': 'invalid', 'source': {}}
        ]
        with pytest.raises(AggregatorError):
            aggregate_from_sources(configs)


class TestExportFunctions:
    """导出函数单元测试"""

    def test_export_to_json(self):
        """测试导出为 JSON"""
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = os.path.join(tmpdir, 'export.json')
            cache = IndicatorCache()
            cache.set('指标1', 100, 'src1')
            cache.set('指标2', 200)

            export_to_json(cache, json_path)

            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            assert data['indicators']['指标1'] == 100
            assert data['indicators']['指标2'] == 200
            assert data['sources']['指标1'] == 'src1'

    def test_export_to_csv(self):
        """测试导出为 CSV"""
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, 'export.csv')
            cache = IndicatorCache()
            cache.set('指标1', 100, 'src1')
            cache.set('指标2', 200, 'src2')

            export_to_csv(cache, csv_path)

            df = pd.read_csv(csv_path)
            assert len(df) == 2
            name_map = {row['name']: row for _, row in df.iterrows()}
            assert name_map['指标1']['value'] == 100
            assert name_map['指标1']['source'] == 'src1'


class TestLoadIndicatorDict:
    """load_indicator_dict 单元测试"""

    def test_load_from_json(self):
        """测试从 JSON 加载"""
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = os.path.join(tmpdir, 'indicators.json')
            data = {'平均住院日': 8.5, '药占比': 0.32}
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(data, f)

            result = load_indicator_dict(json_path)
            assert '平均住院日' in result or '平均住院日'.lower().replace(' ', '_') in result

    def test_load_from_csv(self):
        """测试从 CSV 加载"""
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, 'indicators.csv')
            df = pd.DataFrame({
                '指标名': ['平均住院日', '药占比'],
                '值': [8.5, 0.32]
            })
            df.to_csv(csv_path, index=False, encoding='utf-8')

            result = load_indicator_dict(csv_path)
            assert len(result) >= 2

    def test_load_unsupported_format(self):
        """测试不支持的文件格式"""
        with pytest.raises(AggregatorError):
            load_indicator_dict('test.txt')
