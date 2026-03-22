# 示例数据说明

本目录包含用于等级评审材料生成的示例指标数据。

## 文件说明

| 文件 | 说明 | 适用维度 |
|------|------|----------|
| `sample_indicators.csv` | 医疗质量维度指标 | medical_quality |
| `sample_nursing_indicators.csv` | 护理管理维度指标 | nursing |
| `sample_infection_control_indicators.csv` | 院感控制维度指标 | infection_control |
| `sample_indicators.json` | 多维度综合示例（含所有维度） | all |

## CSV 格式说明

### 列定义

| 列名 | 类型 | 说明 |
|------|------|------|
| dimension | string | 维度名称（如 medical_quality、nursing、infection_control） |
| indicator | string | 指标名称 |
| value | float | 指标数值 |
| unit | string | 单位（如%、天、例、千分率等） |
| period | string | 统计周期（如 2024年） |
| category | string | 指标分类 |

### 单位说明

- `%`：百分比
- `天`：天数
- `例`：病例数
- `人`：人数
- `千分率`：‰（每千人次）
- `DDD`：抗菌药物使用强度（Defined Daily Dose）
- `起`：事件数
- `比值`：比例（如 1:0.61）

## JSON 格式说明

`sample_indicators.json` 包含完整的医院信息和多维度指标数据：

- `hospital_info`：医院基本信息
- `dimensions`：各维度指标数组
  - `name`：指标名称
  - `value`：指标数值
  - `unit`：单位
  - `standard`：评审标准
  - `status`：达标状态（达标/基本达标/未达标）
- `summary`：汇总统计

## 使用方法

### 通过 CLI 使用

```bash
# 使用 CSV 数据生成文档
hospital-accreditation generate --input data/sample_indicators.csv --dimensions medical_quality --output output/

# 使用护理指标
hospital-accreditation generate --input data/sample_nursing_indicators.csv --dimensions nursing --output output/

# 使用多维度综合数据
hospital-accreditation pipeline --data-source data/sample_indicators.json --output-dir output/ --report-format html
```

### 通过 API 使用

```python
import pandas as pd
from src.data_loader import load_csv, load_excel

# 读取医疗质量指标
df = load_csv("data/sample_indicators.csv")
medical_quality = df[df['dimension'] == 'medical_quality']
```

## 数据范围参考

本示例数据基于三级甲等医院的典型数据范围：

- **医疗质量**：平均住院日 5-10 天，药占比 25-35%
- **护理管理**：床护比 1:0.4-1:0.8，压疮发生率 <0.5%
- **院感控制**：院感发生率 <1%，手卫生依从率 >85%

## 自定义数据

如需使用真实数据，请确保：

1. CSV 文件包含上述所有列
2. 数值列为数字类型
3. dimension 值需与系统支持的维度匹配
4. 建议先使用小样本数据测试流程