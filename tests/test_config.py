"""配置模块单元测试"""
import pytest
from src.config import Config, validate_config


class TestConfig:
    def test_config_default_values(self):
        config = Config()
        assert config.source_type == "csv"
        assert config.file_path is None
        assert config.openai_api_key is None
        assert config.llm_model_default == "gpt-4o"

    def test_config_csv_mode(self):
        config = Config(source_type="csv", file_path="data/test.csv")
        assert config.source_type == "csv"
        assert config.file_path == "data/test.csv"

    def test_config_excel_mode(self):
        config = Config(source_type="excel", file_path="data/test.xlsx", sheet_name="Sheet1")
        assert config.source_type == "excel"
        assert config.sheet_name == "Sheet1"

    def test_config_sql_mode(self):
        config = Config(source_type="sql", database_url="sqlite:///test.db")
        assert config.source_type == "sql"

    def test_config_invalid_source_type(self):
        with pytest.raises(ValueError, match="source_type must be csv/excel/sql"):
            Config(source_type="invalid")

    def test_validate_config_csv_missing_file(self):
        config = Config(source_type="csv")
        errors = validate_config(config)
        assert "CSV mode requires FILE_PATH" in errors

    def test_validate_config_excel_missing_file(self):
        config = Config(source_type="excel")
        errors = validate_config(config)
        assert "Excel mode requires FILE_PATH" in errors

    def test_validate_config_excel_missing_sheet(self):
        config = Config(source_type="excel", file_path="data/test.xlsx")
        errors = validate_config(config)
        assert "Excel mode requires SHEET_NAME" in errors

    def test_validate_config_sql_missing_connection(self):
        config = Config(source_type="sql")
        errors = validate_config(config)
        assert "SQL mode requires SQL_CONNECTION or DATABASE_URL" in errors

    def test_validate_config_sql_with_connection(self):
        config = Config(source_type="sql", database_url="sqlite:///test.db")
        errors = validate_config(config)
        assert len(errors) == 0

    def test_validate_config_csv_valid(self):
        config = Config(source_type="csv", file_path="data/test.csv")
        errors = validate_config(config)
        assert len(errors) == 0
