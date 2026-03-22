"""数据配置管理模块"""
import os
from dataclasses import dataclass, field
from typing import Optional
from dotenv import load_dotenv


@dataclass
class Config:
    """数据源配置"""
    source_type: str = "csv"  # csv, excel, sql
    file_path: Optional[str] = None
    sheet_name: Optional[str] = None
    sql_connection: Optional[str] = None
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    llm_model_default: str = "gpt-4o"
    database_url: Optional[str] = None

    def __post_init__(self):
        if self.source_type not in ("csv", "excel", "sql"):
            raise ValueError(f"source_type must be csv/excel/sql, got {self.source_type}")


def load_config() -> Config:
    """从 .env 文件加载配置"""
    load_dotenv()

    config = Config(
        source_type=os.getenv("SOURCE_TYPE", "csv"),
        file_path=os.getenv("FILE_PATH"),
        sheet_name=os.getenv("SHEET_NAME"),
        sql_connection=os.getenv("SQL_CONNECTION"),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
        llm_model_default=os.getenv("LLM_MODEL_DEFAULT", "gpt-4o"),
        database_url=os.getenv("DATABASE_URL"),
    )
    return config


def validate_config(config: Config) -> list[str]:
    """校验配置，返回错误列表"""
    errors = []

    if config.source_type == "csv" and config.file_path is None:
        errors.append("CSV mode requires FILE_PATH")

    if config.source_type == "excel":
        if config.file_path is None:
            errors.append("Excel mode requires FILE_PATH")
        if config.sheet_name is None:
            errors.append("Excel mode requires SHEET_NAME")

    if config.source_type == "sql":
        if config.sql_connection is None and config.database_url is None:
            errors.append("SQL mode requires SQL_CONNECTION or DATABASE_URL")

    return errors
