# 环境配置指南

本文档说明 `hospital-accreditation-doc-generator` 项目中所有环境变量的含义、获取方式及配置方法。

---

## 环境变量列表

### 1. API 密钥配置

#### `OPENAI_API_KEY`

- **含义**: OpenAI API 访问密钥，用于调用 GPT 系列模型生成评审文档
- **获取方式**:
  1. 访问 [OpenAI Platform](https://platform.openai.com/)
  2. 注册账号并完成付费设置
  3. 在 [API Keys](https://platform.openai.com/api-keys) 页面创建新密钥
- **格式**: `sk-...`（以 `sk-` 开头的字符串）
- **示例**: `OPENAI_API_KEY=sk-abc123xyz...`
- **注意**: 请勿将真实密钥提交到代码仓库，仅使用 `.env` 文件本地存储

#### `ANTHROPIC_API_KEY`

- **含义**: Anthropic API 访问密钥，用于调用 Claude 系列模型
- **获取方式**:
  1. 访问 [Anthropic Console](https://console.anthropic.com/)
  2. 注册账号并完成付费设置
  3. 在 API Keys 页面创建新密钥
- **格式**: `sk-ant-...`（以 `sk-ant-` 开头的字符串）
- **示例**: `ANTHROPIC_API_KEY=sk-ant-api03...`
- **注意**: 请勿将真实密钥提交到代码仓库

---

### 2. LLM 模型配置

#### `LLM_MODEL_DEFAULT`

- **含义**: 默认使用的 LLM 模型
- **支持模型列表**:

| 模型标识 | 提供商 | 说明 | 适用场景 |
|----------|--------|------|----------|
| `gpt-4o` | OpenAI | 最新多模态旗舰模型，支持 128K context | 通用场景，推荐首选 |
| `gpt-4o-mini` | OpenAI | 轻量级版 GPT-4o，速度更快，成本更低 | 简单指标生成 |
| `gpt-4-turbo` | OpenAI | GPT-4 增强版，上下文 128K | 高质量需求 |
| `claude-3-5-sonnet-latest` | Anthropic | Claude 3.5 Sonnet 最新版 | 英文内容生成 |
| `claude-3-opus-latest` | Anthropic | Claude 3 Opus，最强推理能力 | 复杂分析任务 |
| `claude-3-haiku-latest` | Anthropic | 轻量级 Claude 3，速度快 | 简单任务 |
| `qwen-plus` | 阿里云通义 | Qwen Plus 版，中文优化 | 中文内容生成 |
| `qwen-max` | 阿里云通义 | Qwen 最强版 | 高质量中文 |
| `qwen-long` | 阿里云通义 | 长文本支持版 | 长文档处理 |
| `deepseek-chat` | DeepSeek | DeepSeek Chat 模型 | 性价比优先 |
| `deepseek-coder` | DeepSeek | 代码专用模型 | 技术文档 |

- **本地模型（需配合 LocalModelClient）**:
  - `ollama/llama3` - Llama 3（需本地安装 Ollama）
  - `ollama/qwen2.5` - Qwen 2.5（需本地安装 Ollama）
  - `ollama/deepseek-v2` - DeepSeek V2

- **示例**: `LLM_MODEL_DEFAULT=gpt-4o`

---

### 3. 数据源配置

#### `SOURCE_TYPE`

- **含义**: 数据源类型
- **可选值**:
  - `csv` - CSV 文件
  - `excel` - Excel 文件
  - `sql` - SQL 数据库
- **示例**: `SOURCE_TYPE=csv`

#### `FILE_PATH`

- **含义**: 数据文件路径（CSV 或 Excel）
- **示例**: `FILE_PATH=data/sample_indicators.csv`

#### `SHEET_NAME`

- **含义**: Excel 文件中的工作表名称
- **示例**: `SHEET_NAME=Sheet1`

#### `SQL_CONNECTION`

- **含义**: SQLAlchemy 数据库连接字符串（SQLite 格式）
- **格式**: `sqlite:///数据库文件名.db`
- **示例**: `SQL_CONNECTION=sqlite:///hospital.db`

#### `DATABASE_URL`

- **含义**: 标准数据库连接 URL（支持 PostgreSQL、MySQL 等）
- **格式说明**:

| 数据库类型 | 格式 | 示例 |
|------------|------|------|
| PostgreSQL | `postgresql://user:password@host:port/dbname` | `postgresql://admin:secret@localhost:5432/hospital` |
| MySQL | `mysql://user:password@host:port/dbname` | `mysql://root:root123@localhost:3306/hospital` |
| SQLite | `sqlite:///path/to/file.db` | `sqlite:///data/hospital.db` |
| SQL Server | `mssql+pyodbc://user:password@host:port/dbname` | `mssql+pyodbc://sa:Password@localhost:1433/hospital` |

- **示例（PostgreSQL）**: `DATABASE_URL=postgresql://user:password@localhost:5432/hospital`

---

## 完整配置示例

### 本地开发（使用 CSV 数据源 + OpenAI）

```bash
# API Keys
OPENAI_API_KEY=sk-your-openai-key-here
ANTHROPIC_API_KEY=sk-ant-your-anthropic-key-here

# LLM Model
LLM_MODEL_DEFAULT=gpt-4o

# Data Source
SOURCE_TYPE=csv
FILE_PATH=data/sample_indicators.csv

# SQL Connection (not used when SOURCE_TYPE=csv)
DATABASE_URL=postgresql://user:password@localhost:5432/hospital
```

### 生产环境（使用 SQL 数据源 + Claude）

```bash
# API Keys
OPENAI_API_KEY=sk-your-openai-key-here
ANTHROPIC_API_KEY=sk-ant-your-anthropic-key-here

# LLM Model
LLM_MODEL_DEFAULT=claude-3-5-sonnet-latest

# Data Source
SOURCE_TYPE=sql
DATABASE_URL=postgresql://prod_user:secure_password@prod-host:5432/hospital_prod
```

### 本地 Ollama（离线环境）

```bash
# 不需要 API Key
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# LLM Model - 使用本地模型
LLM_MODEL_DEFAULT=ollama/llama3

# Data Source
SOURCE_TYPE=csv
FILE_PATH=data/sample_indicators.csv
```

---

## 配置优先级

1. **环境变量**（`.env` 文件）- 最高优先级
2. **代码默认值**（`src/config.py` 中的 `Config` dataclass）

---

## 安全注意事项

1. **不要将 `.env` 文件提交到 Git**
   - 项目已配置 `.gitignore` 排除 `.env` 文件
   - 仅提交 `.env.example` 作为模板

2. **API 密钥保护**
   - 生产环境建议使用环境变量注入，而非 `.env` 文件
   - 定期轮换密钥

3. **数据库密码**
   - 生产环境数据库密码不要明文写在 `.env` 中
   - 使用 Kubernetes Secret、Vault 等密钥管理服务

---

## 本地模型配置（Ollama）

如需使用本地 LLM 模型（如 Ollama），请按以下步骤配置：

1. **安装 Ollama**
   ```bash
   # macOS/Linux
   brew install ollama

   # Windows: 从 https://ollama.com/download 下载安装
   ```

2. **启动 Ollama 服务**
   ```bash
   ollama serve
   ```

3. **拉取模型**
   ```bash
   ollama pull llama3
   ollama pull qwen2.5
   ```

4. **配置环境变量**
   ```bash
   LLM_MODEL_DEFAULT=ollama/llama3
   ```

5. **验证连接**
   ```bash
   curl http://localhost:11434/api/tags
   ```
