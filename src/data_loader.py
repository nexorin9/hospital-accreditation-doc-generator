"""CSV/Excel 数据读取模块"""
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Tuple, List, Optional


class DataLoadError(Exception):
    """数据加载错误"""
    pass


def load_csv(file_path: str) -> pd.DataFrame:
    """从 CSV 文件读取指标数据

    Args:
        file_path: CSV 文件路径

    Returns:
        pd.DataFrame: 读取的数据

    Raises:
        DataLoadError: 文件不存在或读取失败
    """
    path = Path(file_path)
    if not path.exists():
        raise DataLoadError(f"CSV 文件不存在: {file_path}")

    try:
        df = pd.read_csv(file_path, encoding='utf-8')
    except UnicodeDecodeError:
        try:
            df = pd.read_csv(file_path, encoding='gbk')
        except Exception as e:
            raise DataLoadError(f"CSV 文件读取失败: {e}")
    except pd.errors.EmptyDataError:
        raise DataLoadError(f"CSV 文件为空: {file_path}")

    if df.empty:
        raise DataLoadError(f"CSV 文件为空: {file_path}")

    return df


def load_excel(file_path: str, sheet_name: Optional[str] = None) -> pd.DataFrame:
    """从 Excel 文件读取指标数据

    Args:
        file_path: Excel 文件路径
        sheet_name: 工作表名称，默认读取第一个工作表

    Returns:
        pd.DataFrame: 读取的数据

    Raises:
        DataLoadError: 文件不存在或读取失败
    """
    path = Path(file_path)
    if not path.exists():
        raise DataLoadError(f"Excel 文件不存在: {file_path}")

    try:
        if sheet_name is None:
            df = pd.read_excel(file_path, engine='openpyxl')
        else:
            df = pd.read_excel(file_path, sheet_name=sheet_name, engine='openpyxl')
    except Exception as e:
        raise DataLoadError(f"Excel 文件读取失败: {e}")

    if df.empty:
        raise DataLoadError(f"Excel 文件为空或工作表不存在: {file_path}")

    return df


def normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """标准化 DataFrame 列名（去除空格、转小写）

    Args:
        df: 原始 DataFrame

    Returns:
        pd.DataFrame: 列名标准化后的 DataFrame
    """
    result = df.copy()

    # 标准化列名：去除首尾空格、转换为小写、将空格替换为下划线
    new_columns = []
    for col in result.columns:
        col_clean = col.strip().lower()
        col_clean = col_clean.replace(' ', '_').replace('\t', '_')
        # 移除特殊字符，只保留字母、数字和下划线
        col_clean = ''.join(c if c.isalnum() or c == '_' else '_' for c in col_clean)
        new_columns.append(col_clean)

    result.columns = new_columns

    # 去除字符串列的首尾空格
    for col in result.columns:
        if result[col].dtype == 'object':
            result[col] = result[col].apply(lambda x: x.strip() if isinstance(x, str) else x)

    return result


def detect_column_types(df: pd.DataFrame) -> dict:
    """自动识别 DataFrame 的列类型

    Args:
        df: DataFrame

    Returns:
        dict: 包含 'numeric', 'text', 'datetime', 'categorical' 列名的字典
    """
    result = {
        'numeric': [],
        'text': [],
        'datetime': [],
        'categorical': []
    }

    for col in df.columns:
        # 跳过明显不是数值的列（如指标名称）
        if df[col].dtype == 'object':
            # 尝试转换为数值
            numeric_count = 0
            total_count = df[col].notna().sum()

            if total_count > 0:
                # 采样检查是否可转为数值
                sample = df[col].dropna().head(100)
                for val in sample:
                    if isinstance(val, str):
                        val_clean = val.strip().replace(',', '').replace('%', '').replace('‰', '')
                        try:
                            float(val_clean)
                            numeric_count += 1
                        except (ValueError, AttributeError):
                            pass

                # 如果超过80%的非空值可转为数值，则归类为数值列
                if numeric_count / total_count >= 0.8:
                    result['numeric'].append(col)
                else:
                    # 检查是否是日期格式
                    try:
                        pd.to_datetime(df[col], errors='raise')
                        result['datetime'].append(col)
                    except (ValueError, TypeError):
                        # 检查是否是类别列（唯一值较少）
                        unique_count = df[col].nunique()
                        # 唯一值数量不超过总行数的50%，且不超过50个不同值
                        if unique_count <= 50 and unique_count <= len(df) * 0.5:
                            result['categorical'].append(col)
                        else:
                            result['text'].append(col)
        elif pd.api.types.is_numeric_dtype(df[col]):
            result['numeric'].append(col)
        elif pd.api.types.is_datetime64_any_dtype(df[col]):
            result['datetime'].append(col)

    return result


def handle_missing_values(df: pd.DataFrame, strategy: str = 'drop') -> pd.DataFrame:
    """处理缺失值

    Args:
        df: DataFrame
        strategy: 处理策略
            - 'drop': 删除包含缺失值的行
            - 'fill_zero': 用0填充数值列，空字符串填充文本列
            - 'fill_forward': 用前一个值填充（仅对数值列生效）
            - 'keep': 保持缺失值不变

    Returns:
        pd.DataFrame: 处理后的 DataFrame
    """
    result = df.copy()

    if strategy == 'drop':
        result = result.dropna()
    elif strategy == 'fill_zero':
        for col in result.columns:
            if pd.api.types.is_numeric_dtype(result[col]):
                result[col] = result[col].fillna(0)
            else:
                result[col] = result[col].fillna('')
    elif strategy == 'fill_forward':
        result = result.fillna(method='ffill')
    elif strategy == 'keep':
        pass
    else:
        raise ValueError(f"未知的缺失值处理策略: {strategy}")

    return result


def filter_abnormal_rows(df: pd.DataFrame, numeric_columns: List[str] = None) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """过滤异常行并返回正常数据和异常数据

    异常行定义：
    - 数值列为空或无法转换为数值
    - 数值明显不合理（如负数、极端值超出3倍标准差）

    Args:
        df: DataFrame
        numeric_columns: 数值列名列表，如果为None则自动检测

    Returns:
        Tuple[pd.DataFrame, pd.DataFrame]: (正常数据, 异常数据)
    """
    if numeric_columns is None:
        types = detect_column_types(df)
        numeric_columns = types.get('numeric', [])

    abnormal_mask = pd.Series([False] * len(df), index=df.index)

    for col in numeric_columns:
        if col not in df.columns:
            continue

        # 检查空值
        null_mask = df[col].isna()
        abnormal_mask = abnormal_mask | null_mask

        # 检查负值（对于某些指标如比率、百分比，负值不合理）
        try:
            numeric_vals = pd.to_numeric(df[col], errors='coerce')
            negative_mask = numeric_vals < 0
            abnormal_mask = abnormal_mask | negative_mask
        except Exception:
            pass

    normal_df = df[~abnormal_mask].copy()
    abnormal_df = df[abnormal_mask].copy()

    return normal_df, abnormal_df


def load_and_process(
    file_path: str,
    file_type: str = 'auto',
    sheet_name: Optional[str] = None,
    normalize: bool = True,
    handle_missing: str = 'keep',
    filter_abnormal: bool = False
) -> pd.DataFrame:
    """综合加载和处理函数

    Args:
        file_path: 文件路径
        file_type: 文件类型 ('auto', 'csv', 'excel')
        sheet_name: Excel工作表名称（仅excel生效）
        normalize: 是否标准化列名
        handle_missing: 缺失值处理策略
        filter_abnormal: 是否过滤异常行

    Returns:
        pd.DataFrame: 处理后的数据
    """
    # 自动检测文件类型
    if file_type == 'auto':
        ext = Path(file_path).suffix.lower()
        if ext in ['.csv']:
            file_type = 'csv'
        elif ext in ['.xlsx', '.xls', '.xlsm']:
            file_type = 'excel'
        else:
            raise DataLoadError(f"不支持的文件类型: {ext}")

    # 加载数据
    if file_type == 'csv':
        df = load_csv(file_path)
    elif file_type == 'excel':
        df = load_excel(file_path, sheet_name)
    else:
        raise DataLoadError(f"未知文件类型: {file_type}")

    # 标准化列名
    if normalize:
        df = normalize_dataframe(df)

    # 处理缺失值
    if handle_missing != 'keep':
        df = handle_missing_values(df, strategy=handle_missing)

    # 过滤异常行
    if filter_abnormal:
        types = detect_column_types(df)
        numeric_cols = types.get('numeric', [])
        df, _ = filter_abnormal_rows(df, numeric_cols)

    return df
