"""指标数据缓存和聚合模块"""
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd


class AggregatorError(Exception):
    """数据聚合错误"""
    pass


class IndicatorCache:
    """指标数据缓存器

    支持内存缓存和 JSON 文件持久化，用于存储和检索医疗指标数据。
    """

    def __init__(self, persist_path: Optional[str] = None):
        """初始化缓存器

        Args:
            persist_path: JSON 文件持久化路径，如果为 None 则不进行持久化
        """
        self._cache: Dict[str, Any] = {}
        self._sources: Dict[str, str] = {}  # indicator_name -> source
        self.persist_path = persist_path

        if persist_path and os.path.exists(persist_path):
            self._load_from_file()

    def _load_from_file(self) -> None:
        """从 JSON 文件加载缓存数据"""
        try:
            with open(self.persist_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                self._cache = data.get('indicators', {})
                self._sources = data.get('sources', {})
        except (json.JSONDecodeError, IOError) as e:
            raise AggregatorError(f"从文件加载缓存失败: {e}")

    def _save_to_file(self) -> None:
        """将缓存数据保存到 JSON 文件"""
        if not self.persist_path:
            return

        try:
            os.makedirs(os.path.dirname(self.persist_path), exist_ok=True)
            data = {
                'indicators': self._cache,
                'sources': self._sources
            }
            with open(self.persist_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except IOError as e:
            raise AggregatorError(f"保存缓存到文件失败: {e}")

    def set(self, name: str, value: Any, source: Optional[str] = None) -> None:
        """设置指标值

        Args:
            name: 指标名称
            value: 指标值（可以是数值、字符串、字典等）
            source: 数据来源标识
        """
        self._cache[name] = value
        if source:
            self._sources[name] = source

    def get(self, name: str, default: Any = None) -> Any:
        """获取指标值

        Args:
            name: 指标名称
            default: 默认值（指标不存在时返回）

        Returns:
            指标值或默认值
        """
        return self._cache.get(name, default)

    def get_source(self, name: str) -> Optional[str]:
        """获取指标的数据来源

        Args:
            name: 指标名称

        Returns:
            数据来源标识，或 None
        """
        return self._sources.get(name)

    def delete(self, name: str) -> bool:
        """删除指标

        Args:
            name: 指标名称

        Returns:
            是否成功删除
        """
        if name in self._cache:
            del self._cache[name]
            if name in self._sources:
                del self._sources[name]
            return True
        return False

    def list_indicators(self) -> List[str]:
        """列出所有已加载的指标名称

        Returns:
            指标名称列表
        """
        return list(self._cache.keys())

    def list_with_metadata(self) -> List[Dict[str, Any]]:
        """列出所有指标及其元数据

        Returns:
            包含名称、值、来源的字典列表
        """
        result = []
        for name in self._cache:
            result.append({
                'name': name,
                'value': self._cache[name],
                'source': self._sources.get(name)
            })
        return result

    def clear(self) -> None:
        """清空所有缓存数据"""
        self._cache.clear()
        self._sources.clear()

    def persist(self) -> None:
        """手动触发持久化到文件"""
        self._save_to_file()

    def size(self) -> int:
        """返回缓存中的指标数量"""
        return len(self._cache)


def aggregate_from_sources(configs: List[Dict]) -> IndicatorCache:
    """从多个数据源聚合指标数据

    合并多个数据源的同名指标。如果不同数据源的同一指标有不同值，
    保留第一个遇到的值（按 configs 顺序）。

    Args:
        configs: 数据源配置列表，每个配置包含:
            - source_type: 数据源类型 ('csv', 'excel', 'dataframe', 'dict')
            - source: 数据源（文件路径或 DataFrame 或字典）
            - name: 数据源名称（可选）
            - normalize: 是否标准化列名（默认 True，仅对 DataFrame 生效）

    Returns:
        IndicatorCache: 聚合后的缓存实例

    Raises:
        AggregatorError: 数据源配置错误或加载失败
    """
    cache = IndicatorCache()

    for config in configs:
        source_type = config.get('source_type')
        source = config.get('source')
        source_name = config.get('name', source_type)

        if source_type == 'dict':
            # 直接从字典加载
            if not isinstance(source, dict):
                raise AggregatorError(f"dict 类型数据源需要提供字典: {source_name}")
            for key, value in source.items():
                if cache.get(key) is None:
                    cache.set(key, value, source_name)

        elif source_type in ('csv', 'excel'):
            # 从文件加载
            try:
                if source_type == 'csv':
                    df = pd.read_csv(source, encoding='utf-8')
                else:
                    sheet = config.get('sheet_name')
                    df = pd.read_excel(source, sheet_name=sheet, engine='openpyxl')

                # 标准化列名
                if config.get('normalize', True):
                    df.columns = df.columns.str.strip().str.lower()
                    df.columns = df.columns.str.replace(' ', '_', regex=False)

                # 将 DataFrame 转换为指标字典
                for col in df.columns:
                    if cache.get(col) is None:
                        # 取第一行值作为指标值
                        val = df[col].iloc[0] if len(df) > 0 else None
                        cache.set(col, val, source_name)
            except Exception as e:
                raise AggregatorError(f"从 {source_name} 加载数据失败: {e}")

        elif source_type == 'dataframe':
            # 直接从 DataFrame 加载
            if not isinstance(source, pd.DataFrame):
                raise AggregatorError(f"dataframe 类型数据源需要提供 DataFrame: {source_name}")
            df = source.copy()
            if config.get('normalize', True):
                df.columns = df.columns.str.strip().str.lower()
                df.columns = df.columns.str.replace(' ', '_', regex=False)

            for col in df.columns:
                if cache.get(col) is None:
                    val = df[col].iloc[0] if len(df) > 0 else None
                    cache.set(col, val, source_name)

        else:
            raise AggregatorError(f"不支持的数据源类型: {source_type}")

    return cache


def export_to_json(cache: IndicatorCache, output_path: str) -> None:
    """将缓存导出为 JSON 文件

    Args:
        cache: 指标缓存实例
        output_path: 输出文件路径
    """
    data = {
        'indicators': cache._cache,
        'sources': cache._sources
    }
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def export_to_csv(cache: IndicatorCache, output_path: str) -> None:
    """将缓存导出为 CSV 文件

    Args:
        cache: 指标缓存实例
        output_path: 输出文件路径
    """
    indicators = cache.list_with_metadata()
    if not indicators:
        # 空数据时创建仅有表头的文件
        df = pd.DataFrame(columns=['name', 'value', 'source'])
    else:
        df = pd.DataFrame(indicators)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path, index=False, encoding='utf-8')


def load_indicator_dict(
    file_path: str,
    normalize: bool = True
) -> Dict[str, Any]:
    """从 CSV/Excel/JSON 文件加载指标字典

    Args:
        file_path: 文件路径
        normalize: 是否标准化列名/键名

    Returns:
        Dict[str, Any]: 指标名称到值的字典
    """
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext == '.json':
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if normalize:
                return {k.strip().lower().replace(' ', '_'): v for k, v in data.items()}
            return data
    elif ext in ('.csv', '.xlsx', '.xls'):
        if ext == '.csv':
            try:
                df = pd.read_csv(file_path, encoding='utf-8')
            except UnicodeDecodeError:
                df = pd.read_csv(file_path, encoding='gbk')
        else:
            df = pd.read_excel(file_path, engine='openpyxl')

        if normalize:
            df.columns = df.columns.str.strip().str.lower()
            df.columns = df.columns.str.replace(' ', '_', regex=False)

        return {row.iloc[0]: row.iloc[1] if len(row) > 1 else None
                for _, row in df.iterrows()}
    else:
        raise AggregatorError(f"不支持的文件类型: {ext}")
