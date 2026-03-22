# 等级评审材料自动生成与校验系统

Hospital Accreditation Document Generator — 从 HIS/电子病历数据自动生成符合等级评审格式要求的文字材料，同时用规则引擎校验关键数值是否与源数据一致，输出不一致报告。

## 项目简介

本系统解决医院等级评审中**材料准备耗时长、人工核对容易出错**的痛点：

1. **自动生成**：从指标数据（CSV/Excel/SQL）自动生成符合评审格式的文字材料
2. **数值校验**：用规则引擎提取生成文本中的数值，与源数据进行一致性校验
3. **多维支持**：支持医疗质量、护理管理、院感控制、医疗安全管理等多个评审维度
4. **双模式**：提供 CLI 命令行和 Web 界面两种使用方式

## 评审维度

- 医疗质量：平均住院日、药占比、手术并发症率、死亡率等
- 护理管理：床护比、翻身率、导尿管相关感染等
- 院感控制：院感发生率、手卫生依从性等
- 医疗安全管理：不良事件报告率等

## 技术栈

- **Python 3.11+**
- **LLM 支持**：OpenAI GPT-4 / Claude / 本地模型（Ollama）
- **数据源**：CSV、Excel、SQL 数据库
- **CLI**：Click
- **Web**：Flask + FastAPI
- **文档导出**：Word (python-docx)

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置 API Key

```bash
cp .env.example .env
# 编辑 .env，填入您的 API Key
```

### 3. 准备指标数据

将医院指标数据放入 `data/` 目录，支持 CSV、Excel、JSON 格式。

### 4. 生成评审材料（CLI）

```bash
# 完整流程：生成 + 校验
python -m src.cli pipeline --data-source data/sample_indicators.csv --output-dir output/

# 仅生成文档
python -m src.cli generate --input data/sample_indicators.csv --dimensions medical_quality --output result.txt

# 仅校验文档
python -m src.cli verify --document result.txt --indicators data/sample_indicators.csv
```

### 5. 使用 Web 界面

```bash
python -m src.web_app
# 访问 http://localhost:5000
```

或使用 FastAPI：

```bash
uvicorn src.api:app --reload
# 访问 http://localhost:8000/docs
```

## 数据格式

### CSV 格式示例

```csv
dimension,indicator,value,unit,period
medical_quality,平均住院日,7.2,天,2024年
medical_quality,药占比,28.5,%,2024年
medical_quality,手术并发症率,1.2,%,2024年
nursing,床护比,1:0.6,比值,2024年
infection_control,院感发生率,0.8,%,2024年
```

## 技术架构

```
┌─────────────────────────────────────────────────────┐
│                    CLI / Web                         │
├─────────────────────────────────────────────────────┤
│  document_generator  │  verification_engine         │
│  (LLM + Prompt)      │  (Rule Engine)               │
├─────────────────────────────────────────────────────┤
│  data_loader  │  sql_loader  │  data_aggregator     │
├─────────────────────────────────────────────────────┤
│  llm_client (OpenAI / Claude / Local)               │
└─────────────────────────────────────────────────────┘
```

## 项目结构

```
hospital-accreditation-doc-generator/
├── src/
│   ├── cli.py           # CLI 主入口
│   ├── config.py        # 配置管理
│   ├── data_loader.py   # CSV/Excel 读取
│   ├── sql_loader.py    # SQL 数据读取
│   ├── llm_client.py    # LLM API 调用
│   ├── document_generator.py  # 文档生成
│   ├── verification_engine.py # 数值校验
│   ├── report_generator.py   # 报告生成
│   ├── web_app.py       # Flask Web
│   ├── api.py           # FastAPI
│   └── ...
├── templates/
│   └── *.j2             # Jinja2 模板
├── data/
│   └── sample_*.csv     # 示例数据
├── tests/
│   └── test_*.py        # 单元测试
├── requirements.txt
└── README.md
```

## 快速开始（5步上手）

### 第1步：安装依赖

```bash
pip install -r requirements.txt
```

### 第2步：配置 API Key

```bash
cp .env.example .env
# 编辑 .env，填入您的 API Key
# OPENAI_API_KEY=sk-xxx
# 或使用 ANTHROPIC_API_KEY=sk-xxx（Claude）
```

### 第3步：准备指标数据

将医院指标数据放入 `data/` 目录，或直接使用示例数据：

```bash
# 查看示例数据
ls data/sample_*.csv
```

### 第4步：生成评审材料

```bash
# 完整流程（推荐）：生成 + 校验一体化
python -m src.cli pipeline --data-source data/sample_indicators.csv --output-dir output/

# 或分步执行
python -m src.cli generate --input data/sample_indicators.csv --dimensions medical_quality --output result.md
```

### 第5步：查看结果

```bash
# 查看生成的文档
cat output/generated_document.md

# 查看校验报告
cat output/verification_report.txt
```

---

## CLI 命令详解

### 主命令

```bash
python -m src.cli --help
```

输出：

```
🏥 等级评审材料自动生成与校验系统

选项:
  --verbose, -v    显示详细日志（DEBUG 级别）
  --log-level      日志级别（默认 INFO）
  --log-json       输出 JSON 格式日志
  --help           显示帮助信息
```

### generate 子命令 — 生成文档

```bash
python -m src.cli generate --help
```

输出：

```
用法: python -m src.cli generate [选项]

从指标数据生成评审文档

选项:
  --input, -i TEXT  指标数据文件（CSV/Excel/JSON）  [必需]
  --output, -o TEXT 输出文档路径（.txt/.md）        [必需]
  --dimensions, -d TEXT
                    维度列表，逗号分隔
                    (medical_quality/nursing/infection_control/medical_safety/all)
                    [默认: all]
  --model, -m TEXT  LLM 模型（默认从环境变量或 gpt-4o）
  --dry-run         仅验证数据，不调用 LLM
  --help            显示帮助信息
```

**示例：**

```bash
# 使用所有维度生成文档
python -m src.cli generate -i data/sample_indicators.csv -o result.md

# 仅生成医疗质量维度
python -m src.cli generate -i data/sample_indicators.csv -d medical_quality -o medical_quality.md

# 生成多个指定维度
python -m src.cli generate -i data/sample_indicators.csv -d medical_quality,nursing -o multi_dim.md

# 使用 Claude 模型
python -m src.cli generate -i data/sample_indicators.csv -o result.md -m claude-3-5-sonnet

# 验证数据格式（不调用 LLM）
python -m src.cli generate -i data/sample_indicators.csv -o result.md --dry-run
```

### verify 子命令 — 校验文档

```bash
python -m src.cli verify --help
```

输出：

```
用法: python -m src.cli verify [选项]

校验文档中的数值与源数据是否一致

选项:
  --document, -d TEXT    待校验的文档文件                    [必需]
  --indicators, -i TEXT 源指标数据文件（CSV/Excel/JSON）    [必需]
  --output, -o TEXT     校验报告输出路径（默认输出到控制台）
  --format, -f TEXT     报告格式 [text|json|html|csv]       [默认: text]
  --tolerance, -t FLOAT
                        容差率（默认 1%）
  --help                显示帮助信息
```

**示例：**

```bash
# 校验文档（输出到控制台）
python -m src.cli verify -d result.md -i data/sample_indicators.csv

# 输出到文件（HTML 格式）
python -m src.cli verify -d result.md -i data/sample_indicators.csv -o report.html -f html

# 输出 JSON 格式（便于程序处理）
python -m src.cli verify -d result.md -i data/sample_indicators.csv -o report.json -f json

# 自定义容差率（5%）
python -m src.cli verify -d result.md -i data/sample_indicators.csv -t 0.05
```

### pipeline 子命令 — 完整流程

```bash
python -m src.cli pipeline --help
```

输出：

```
用法: python -m src.cli pipeline [选项]

完整流程：生成文档 + 校验

选项:
  --data-source, -s TEXT  指标数据文件（CSV/Excel/JSON）    [必需]
  --output-dir, -o TEXT   输出目录                          [默认: ./output]
  --report-format, -f TEXT
                          报告格式 [text|json|html|csv]     [默认: text]
  --dimensions, -d TEXT   维度列表                          [默认: all]
  --model, -m TEXT        LLM 模型
  --dry-run               仅验证数据，不调用 LLM
  --help                  显示帮助信息
```

**示例：**

```bash
# 完整流程（推荐）
python -m src.cli pipeline -s data/sample_indicators.csv -o output/

# 指定输出格式
python -m src.cli pipeline -s data/sample_indicators.csv -o output/ -f html

# 仅验证（dry-run）
python -m src.cli pipeline -s data/sample_indicators.csv -o output/ --dry-run

# 使用指定模型和维度
python -m src.cli pipeline -s data/sample_indicators.json -o output/ -d medical_quality,nursing -m gpt-4o
```

### config 子命令 — 配置管理

```bash
python -m src.cli config --help
```

输出：

```
用法: python -m src.cli config [选项]

配置管理命令

选项:
  save   保存当前配置到文件
  load   从文件加载配置
  info   显示当前配置信息
  reset  重置配置为默认值
  --help 显示帮助信息
```

**示例：**

```bash
# 查看当前配置
python -m src.cli config info

# 保存配置（不含 API keys）
python -m src.cli config save -p myconfig.json

# 保存配置（含加密 API keys）
python -m src.cli config save -p myconfig.json --include-api-keys

# 加载配置
python -m src.cli config load -p myconfig.json

# 重置配置
python -m src.cli config reset
```

---

## 数据格式规范

### CSV 格式

```csv
dimension,indicator,value,unit,period,category
medical_quality,平均住院日,7.2,天,2024年,效率指标
medical_quality,药占比,28.5,%,2024年,费用指标
medical_quality,手术并发症率,1.2,%,2024年,质量指标
medical_quality,住院死亡率,0.35,%,2024年,质量指标
nursing,床护比,0.61,比值,2024年,人力资源
nursing,压疮发生率,0.12,%,2024年,安全管理
infection_control,院感发生率,0.45,%,2024年,院感管理
infection_control,手卫生依从率,92.5,%,2024年,基础感控
medical_safety,不良事件报告率,98.2,%,2024年,安全管理
```

### Excel 格式

Excel 文件支持多 Sheet，Sheet 名对应维度：

| Sheet 名 | 对应维度 |
|----------|----------|
| medical_quality | 医疗质量 |
| nursing | 护理管理 |
| infection_control | 院感控制 |
| medical_safety | 医疗安全管理 |

列定义与 CSV 相同。

### JSON 格式

```json
{
  "hospital_info": {
    "name": "某某医院",
    "level": "三级甲等",
    "period": "2024年"
  },
  "indicators": [
    {
      "dimension": "medical_quality",
      "indicator": "平均住院日",
      "value": 7.2,
      "unit": "天",
      "period": "2024年",
      "standard": "≤8天",
      "status": "达标"
    }
  ]
}
```

---

## Web 界面使用

### Flask Web 应用

```bash
python -m src.web_app
# 访问 http://localhost:5000
```

### FastAPI（推荐）

```bash
uvicorn src.api:app --reload --host 0.0.0.0 --port 8000
# 访问 http://localhost:8000
# API 文档 http://localhost:8000/docs
```

### Web 界面流程图

```
┌─────────────────────────────────────────────────────────────────┐
│                    Web 界面操作流程                               │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────┐     ┌──────────────┐     ┌──────────────────┐    │
│  │  上传数据  │ ──▶ │  选择维度     │ ──▶ │  生成文档        │    │
│  │  CSV/Excel│     │  ☐医疗质量   │     │  LLM 正在生成... │    │
│  └──────────┘     │  ☐护理管理   │     └──────────────────┘    │
│                    │  ☐院感控制   │              │              │
│                    │  ☐医疗安全   │              ▼              │
│                    └──────────────┘     ┌──────────────────┐    │
│                                         │  校验报告         │    │
│                    ┌──────────────┐     │  ✓ 一致: 10      │    │
│                    │  下载报告     │ ◀── │  ✗ 不一致: 2     │    │
│                    │  txt/html    │     │  ⚠ 严重: 1       │    │
│                    └──────────────┘     └──────────────────┘    │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Dockerfile 部署

### 构建镜像

```bash
docker build -t hospital-accreditation .
```

### 运行容器

```bash
# 运行 CLI
docker run --rm -v $(pwd)/data:/app/data hospital-accreditation pipeline -s /app/data/sample_indicators.csv -o /app/output

# 运行 Web 服务
docker run -p 8000:8000 -v $(pwd)/data:/app/data hospital-accreditation
```

### docker-compose（推荐）

```bash
# 启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

---

## 常见问题 FAQ

### Q1: 提示 "API key not found" 怎么办？

```bash
# 检查环境变量
echo $OPENAI_API_KEY

# 或创建 .env 文件
cp .env.example .env
# 编辑填入真实 API Key
```

### Q2: 如何使用本地模型（如 Ollama）？

```bash
# 安装 Ollama
# ollama serve

# 设置环境变量
export LLM_MODEL_DEFAULT=ollama/qwen-plus

# 或在命令中指定
python -m src.cli generate -i data/sample.csv -o out.md -m local
```

### Q3: 支持哪些 LLM 模型？

| 提供商 | 模型列表 |
|--------|----------|
| OpenAI | gpt-4o, gpt-4o-mini, gpt-4-turbo, gpt-3.5-turbo |
| Anthropic | claude-3-5-sonnet, claude-3-opus, claude-3-haiku |
| 本地/Ollama | qwen-plus, qwen-max, deepseek-chat, llama3 |

### Q4: 生成的文档数值与源数据不一致正常吗？

正常，这是**故意设计**的校验流程。系统会：
1. 自动提取文档中的数值
2. 与源数据进行比对
3. 标记偏差超过容差（默认1%）的项目

不一致 ≠ 错误，而是需要人工复核的提示。

### Q5: 如何调整校验容差？

```bash
# 默认 1% 容差
python -m src.cli verify -d doc.md -i data.csv -t 0.01

# 放宽到 5%
python -m src.cli verify -d doc.md -i data.csv -t 0.05
```

### Q6: 数据文件太大怎么办？

```bash
# 1. 使用 dry-run 验证格式
python -m src.cli pipeline -s data.csv --dry-run

# 2. 使用 --dimensions 限制维度
python -m src.cli pipeline -s data.csv -d medical_quality

# 3. 分批处理（未来版本支持）
```

### Q7: Web 界面支持流式生成吗？

支持。FastAPI 版本在 `/api/stream-generate` 路由支持 SSE 流式输出：

```bash
curl -N http://localhost:8000/api/stream-generate \
  -X POST -H "Content-Type: application/json" \
  -d '{"indicators": [...], "dimensions": ["medical_quality"]}'
```

### Q8: 如何导出为 Word 格式？

```bash
# 安装额外依赖
pip install python-docx

# 使用 exporters 模块
python -m src.cli generate -i data.csv -o result.md
# 后续可通过 Web 界面导出为 .docx
```

---

## 开发

```bash
# 运行测试
pytest tests/ -v

# 代码检查
ruff check src/

# 运行 lint
npm run lint  # 如果有 package.json
```

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
