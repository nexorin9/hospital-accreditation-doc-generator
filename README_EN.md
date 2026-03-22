# Hospital Accreditation Document Generator

Hospital Accreditation Document Generator — Automatically generates text materials in accreditation review format from HIS/EHR data, while using a rule engine to verify whether key numerical values are consistent with the source data, outputting inconsistency reports.

## Project Overview

This system addresses the pain point of **time-consuming material preparation and error-prone manual verification** in hospital accreditation reviews:

1. **Automatic Generation**: Automatically generates text materials in review format from indicator data (CSV/Excel/SQL)
2. **Numerical Verification**: Uses a rule engine to extract numerical values from generated text and perform consistency verification against source data
3. **Multi-dimensional Support**: Supports multiple review dimensions including medical quality, nursing management, infection control, and medical safety management
4. **Dual Mode**: Provides both CLI command-line and Web interface usage options

## Review Dimensions

- Medical Quality: Average length of stay, medication ratio, surgical complication rate, mortality rate, etc.
- Nursing Management: Bed-to-nurse ratio, turning rate, catheter-associated urinary tract infections, etc.
- Infection Control: Infection rate, hand hygiene compliance, etc.
- Medical Safety Management: Adverse event reporting rate, etc.

## Tech Stack

- **Python 3.11+**
- **LLM Support**: OpenAI GPT-4 / Claude / Local models (Ollama)
- **Data Sources**: CSV, Excel, SQL databases
- **CLI**: Click
- **Web**: Flask + FastAPI
- **Document Export**: Word (python-docx)

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure API Key

```bash
cp .env.example .env
# Edit .env and fill in your API Key
```

### 3. Prepare Indicator Data

Place hospital indicator data into the `data/` directory, supporting CSV, Excel, and JSON formats.

### 4. Generate Review Materials (CLI)

```bash
# Full pipeline: generate + verify
python -m src.cli pipeline --data-source data/sample_indicators.csv --output-dir output/

# Generate document only
python -m src.cli generate --input data/sample_indicators.csv --dimensions medical_quality --output result.txt

# Verify document only
python -m src.cli verify --document result.txt --indicators data/sample_indicators.csv
```

### 5. Use Web Interface

```bash
python -m src.web_app
# Visit http://localhost:5000
```

Or use FastAPI:

```bash
uvicorn src.api:app --reload
# Visit http://localhost:8000/docs
```

## Data Format

### CSV Format Example

```csv
dimension,indicator,value,unit,period
medical_quality,Average Length of Stay,7.2,days,2024
medical_quality,Medication Ratio,28.5,%,2024
medical_quality,Surgical Complication Rate,1.2,%,2024
nursing,Bed-to-Nurse Ratio,1:0.6,ratio,2024
infection_control,Infection Rate,0.8,%,2024
```

## Technical Architecture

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

## Project Structure

```
hospital-accreditation-doc-generator/
├── src/
│   ├── cli.py           # CLI main entry
│   ├── config.py        # Configuration management
│   ├── data_loader.py   # CSV/Excel reader
│   ├── sql_loader.py    # SQL data reader
│   ├── llm_client.py    # LLM API calls
│   ├── document_generator.py  # Document generation
│   ├── verification_engine.py # Numerical verification
│   ├── report_generator.py   # Report generation
│   ├── web_app.py       # Flask Web
│   ├── api.py           # FastAPI
│   └── ...
├── templates/
│   └── *.j2             # Jinja2 templates
├── data/
│   └── sample_*.csv     # Sample data
├── tests/
│   └── test_*.py        # Unit tests
├── requirements.txt
└── README.md
```

## Quick Start (5 Steps)

### Step 1: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 2: Configure API Key

```bash
cp .env.example .env
# Edit .env and fill in your API Key
# OPENAI_API_KEY=sk-xxx
# Or use ANTHROPIC_API_KEY=sk-xxx (Claude)
```

### Step 3: Prepare Indicator Data

Place hospital indicator data into the `data/` directory, or use sample data directly:

```bash
# View sample data
ls data/sample_*.csv
```

### Step 4: Generate Review Materials

```bash
# Full pipeline (recommended): generate + verify integrated
python -m src.cli pipeline --data-source data/sample_indicators.csv --output-dir output/

# Or execute step by step
python -m src.cli generate --input data/sample_indicators.csv --dimensions medical_quality --output result.md
```

### Step 5: View Results

```bash
# View generated document
cat output/generated_document.md

# View verification report
cat output/verification_report.txt
```

---

## CLI Command Details

### Main Command

```bash
python -m src.cli --help
```

Output:

```
🏥 Hospital Accreditation Document Generator

Options:
  --verbose, -v    Show detailed logs (DEBUG level)
  --log-level      Log level (default INFO)
  --log-json       Output logs in JSON format
  --help           Show help information
```

### generate Subcommand — Generate Document

```bash
python -m src.cli generate --help
```

Output:

```
Usage: python -m src.cli generate [OPTIONS]

Generate review document from indicator data

Options:
  --input, -i TEXT  Indicator data file (CSV/Excel/JSON)  [required]
  --output, -o TEXT Output document path (.txt/.md)        [required]
  --dimensions, -d TEXT
                    Comma-separated dimension list
                    (medical_quality/nursing/infection_control/medical_safety/all)
                    [default: all]
  --model, -m TEXT  LLM model (default from env or gpt-4o)
  --dry-run         Validate data only, do not call LLM
  --help            Show help information
```

**Examples:**

```bash
# Generate document using all dimensions
python -m src.cli generate -i data/sample_indicators.csv -o result.md

# Generate only medical quality dimension
python -m src.cli generate -i data/sample_indicators.csv -d medical_quality -o medical_quality.md

# Generate multiple specified dimensions
python -m src.cli generate -i data/sample_indicators.csv -d medical_quality,nursing -o multi_dim.md

# Use Claude model
python -m src.cli generate -i data/sample_indicators.csv -o result.md -m claude-3-5-sonnet

# Validate data format (without calling LLM)
python -m src.cli generate -i data/sample_indicators.csv -o result.md --dry-run
```

### verify Subcommand — Verify Document

```bash
python -m src.cli verify --help
```

Output:

```
Usage: python -m src.cli verify [OPTIONS]

Verify whether numerical values in the document are consistent with source data

Options:
  --document, -d TEXT    Document file to verify                    [required]
  --indicators, -i TEXT  Source indicator data file (CSV/Excel/JSON) [required]
  --output, -o TEXT     Verification report output path (default: console)
  --format, -f TEXT     Report format [text|json|html|csv]           [default: text]
  --tolerance, -t FLOAT
                        Tolerance rate (default 1%)
  --help                Show help information
```

**Examples:**

```bash
# Verify document (output to console)
python -m src.cli verify -d result.md -i data/sample_indicators.csv

# Output to file (HTML format)
python -m src.cli verify -d result.md -i data/sample_indicators.csv -o report.html -f html

# Output JSON format (for program processing)
python -m src.cli verify -d result.md -i data/sample_indicators.csv -o report.json -f json

# Custom tolerance rate (5%)
python -m src.cli verify -d result.md -i data/sample_indicators.csv -t 0.05
```

### pipeline Subcommand — Full Pipeline

```bash
python -m src.cli pipeline --help
```

Output:

```
Usage: python -m src.cli pipeline [OPTIONS]

Full pipeline: generate document + verify

Options:
  --data-source, -s TEXT  Indicator data file (CSV/Excel/JSON)    [required]
  --output-dir, -o TEXT   Output directory                          [default: ./output]
  --report-format, -f TEXT
                          Report format [text|json|html|csv]         [default: text]
  --dimensions, -d TEXT   Dimension list                          [default: all]
  --model, -m TEXT        LLM model
  --dry-run               Validate data only, do not call LLM
  --help                  Show help information
```

**Examples:**

```bash
# Full pipeline (recommended)
python -m src.cli pipeline -s data/sample_indicators.csv -o output/

# Specify output format
python -m src.cli pipeline -s data/sample_indicators.csv -o output/ -f html

# Verify only (dry-run)
python -m src.cli pipeline -s data/sample_indicators.csv -o output/ --dry-run

# Use specified model and dimensions
python -m src.cli pipeline -s data/sample_indicators.json -o output/ -d medical_quality,nursing -m gpt-4o
```

### config Subcommand — Configuration Management

```bash
python -m src.cli config --help
```

Output:

```
Usage: python -m src.cli config [OPTIONS]

Configuration management command

Options:
  save   Save current configuration to file
  load   Load configuration from file
  info   Display current configuration information
  reset  Reset configuration to default values
  --help Show help information
```

**Examples:**

```bash
# View current configuration
python -m src.cli config info

# Save configuration (without API keys)
python -m src.cli config save -p myconfig.json

# Save configuration (with encrypted API keys)
python -m src.cli config save -p myconfig.json --include-api-keys

# Load configuration
python -m src.cli config load -p myconfig.json

# Reset configuration
python -m src.cli config reset
```

---

## Data Format Specification

### CSV Format

```csv
dimension,indicator,value,unit,period,category
medical_quality,Average Length of Stay,7.2,days,2024,Efficiency Indicator
medical_quality,Medication Ratio,28.5,%,2024,Cost Indicator
medical_quality,Surgical Complication Rate,1.2,%,2024,Quality Indicator
medical_quality,Inpatient Mortality Rate,0.35,%,2024,Quality Indicator
nursing,Bed-to-Nurse Ratio,0.61,ratio,2024,Human Resources
nursing,Pressure Ulcer Incidence,0.12,%,2024,Safety Management
infection_control,Infection Rate,0.45,%,2024,Infection Management
infection_control,Hand Hygiene Compliance,92.5,%,2024,Basic Infection Control
medical_safety,Adverse Event Reporting Rate,98.2,%,2024,Safety Management
```

### Excel Format

Excel files support multiple sheets, with sheet names corresponding to dimensions:

| Sheet Name | Corresponding Dimension |
|------------|------------------------|
| medical_quality | Medical Quality |
| nursing | Nursing Management |
| infection_control | Infection Control |
| medical_safety | Medical Safety Management |

Column definitions are the same as CSV.

### JSON Format

```json
{
  "hospital_info": {
    "name": "Sample Hospital",
    "level": "Class A Tertiary",
    "period": "2024"
  },
  "indicators": [
    {
      "dimension": "medical_quality",
      "indicator": "Average Length of Stay",
      "value": 7.2,
      "unit": "days",
      "period": "2024",
      "standard": "≤8 days",
      "status": "Compliant"
    }
  ]
}
```

---

## Web Interface Usage

### Flask Web Application

```bash
python -m src.web_app
# Visit http://localhost:5000
```

### FastAPI (Recommended)

```bash
uvicorn src.api:app --reload --host 0.0.0.0 --port 8000
# Visit http://localhost:8000
# API Documentation http://localhost:8000/docs
```

### Web Interface Flowchart

```
┌─────────────────────────────────────────────────────────────────┐
│                    Web Interface Operation Flow                  │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────┐     ┌──────────────┐     ┌──────────────────┐    │
│  │ Upload   │ ──▶ │ Select       │ ──▶ │ Generate         │    │
│  │ Data     │     │ Dimensions   │     │ Document         │    │
│  │CSV/Excel │     │ ☐Med Quality │     │ LLM generating...│    │
│  └──────────┘     │ ☐Nursing     │     └──────────────────┘    │
│                    │ ☐Infection  │              │              │
│                    │ ☐Med Safety │              ▼              │
│                    └──────────────┘     ┌──────────────────┐    │
│                                         │ Verification      │    │
│                    ┌──────────────┐     │ Report           │    │
│                    │ Download     │ ◀── │ ✓ Consistent: 10 │    │
│                    │ Report       │     │ ✗ Inconsistent: 2│    │
│                    │ txt/html     │     │ ⚠ Severe: 1      │    │
│                    └──────────────┘     └──────────────────┘    │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Dockerfile Deployment

### Build Image

```bash
docker build -t hospital-accreditation .
```

### Run Container

```bash
# Run CLI
docker run --rm -v $(pwd)/data:/app/data hospital-accreditation pipeline -s /app/data/sample_indicators.csv -o /app/output

# Run Web Service
docker run -p 8000:8000 -v $(pwd)/data:/app/data hospital-accreditation
```

### docker-compose (Recommended)

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

---

## FAQ

### Q1: What to do if "API key not found" is displayed?

```bash
# Check environment variable
echo $OPENAI_API_KEY

# Or create .env file
cp .env.example .env
# Edit and fill in the real API Key
```

### Q2: How to use local models (like Ollama)?

```bash
# Install Ollama
# ollama serve

# Set environment variable
export LLM_MODEL_DEFAULT=ollama/qwen-plus

# Or specify in command
python -m src.cli generate -i data/sample.csv -o out.md -m local
```

### Q3: Which LLM models are supported?

| Provider | Model List |
|----------|------------|
| OpenAI | gpt-4o, gpt-4o-mini, gpt-4-turbo, gpt-3.5-turbo |
| Anthropic | claude-3-5-sonnet, claude-3-opus, claude-3-haiku |
| Local/Ollama | qwen-plus, qwen-max, deepseek-chat, llama3 |

### Q4: Is it normal for generated document values to differ from source data?

Yes, this is **intentionally designed** as the verification workflow. The system will:
1. Automatically extract numerical values from the document
2. Compare with source data
3. Flag items where deviation exceeds tolerance (default 1%)

Inconsistency ≠ Error, but rather a prompt requiring manual review.

### Q5: How to adjust verification tolerance?

```bash
# Default 1% tolerance
python -m src.cli verify -d doc.md -i data.csv -t 0.01

# Relax to 5%
python -m src.cli verify -d doc.md -i data.csv -t 0.05
```

### Q6: What if the data file is too large?

```bash
# 1. Use dry-run to validate format
python -m src.cli pipeline -s data.csv --dry-run

# 2. Use --dimensions to limit dimensions
python -m src.cli pipeline -s data.csv -d medical_quality

# 3. Batch processing (supported in future versions)
```

### Q7: Does the Web interface support streaming generation?

Yes. The FastAPI version supports SSE streaming output on the `/api/stream-generate` route:

```bash
curl -N http://localhost:8000/api/stream-generate \
  -X POST -H "Content-Type: application/json" \
  -d '{"indicators": [...], "dimensions": ["medical_quality"]}'
```

### Q8: How to export to Word format?

```bash
# Install additional dependency
pip install python-docx

# Use exporters module
python -m src.cli generate -i data.csv -o result.md
# Then export to .docx via Web interface
```

---

## Development

```bash
# Run tests
pytest tests/ -v

# Code check
ruff check src/

# Run lint
npm run lint  # if package.json exists
```

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
