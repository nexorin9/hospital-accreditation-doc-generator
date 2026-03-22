"""settings.py 单元测试"""
import os
import json
import tempfile
import pytest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from src.settings import (
    UserSettings,
    load_settings,
    save_settings,
    reset_settings,
    get_settings_info,
    _encrypt_value,
    _decrypt_value,
    SETTINGS_DIR,
)


class TestUserSettings:
    """UserSettings 数据类测试"""

    def test_default_values(self):
        """测试默认值"""
        settings = UserSettings()
        assert settings.default_model == "gpt-4o"
        assert settings.default_provider == "openai"
        assert settings.default_output_dir == "./output"
        assert settings.encryption_enabled is True

    def test_to_dict_encrypts_api_keys(self):
        """测试 to_dict 加密 API keys"""
        settings = UserSettings(
            openai_api_key="sk-test123",
            anthropic_api_key="sk-ant-test456",
        )
        data = settings.to_dict()

        assert data["openai_api_key"].startswith("ENC:")
        assert data["anthropic_api_key"].startswith("ENC:")

    def test_from_dict_decrypts_api_keys(self):
        """测试 from_dict 解密 API keys"""
        # 先加密
        encrypted_openai = _encrypt_value("sk-test123")
        encrypted_anthropic = _encrypt_value("sk-ant-test456")

        data = {
            "openai_api_key": encrypted_openai,
            "anthropic_api_key": encrypted_anthropic,
            "default_model": "gpt-4o",
            "default_provider": "openai",
            "default_output_dir": "./output",
            "default_report_format": "text",
            "default_source_type": "csv",
            "default_file_path": None,
            "default_sheet_name": None,
            "encryption_enabled": True,
            "recent_dimensions": [],
            "recent_data_files": [],
        }

        settings = UserSettings.from_dict(data)
        assert settings.openai_api_key == "sk-test123"
        assert settings.anthropic_api_key == "sk-ant-test456"

    def test_add_recent_dimension(self):
        """测试添加最近使用的维度"""
        settings = UserSettings()
        settings.add_recent_dimension("medical_quality")
        assert "medical_quality" in settings.recent_dimensions

        settings.add_recent_dimension("nursing")
        assert settings.recent_dimensions[0] == "nursing"

    def test_add_recent_data_file(self):
        """测试添加最近使用的数据文件"""
        settings = UserSettings()
        settings.add_recent_data_file("/path/to/file1.csv")
        settings.add_recent_data_file("/path/to/file2.csv")
        assert settings.recent_data_files[0] == "/path/to/file2.csv"
        assert settings.recent_data_files[1] == "/path/to/file1.csv"


class TestLoadSaveSettings:
    """load_settings / save_settings 测试"""

    def test_save_and_load_settings(self):
        """测试保存和加载配置"""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "settings.json"

            settings = UserSettings(
                openai_api_key="sk-test-save",
                default_model="claude-3-5-sonnet",
                default_output_dir="/tmp/output",
            )

            assert save_settings(settings, str(config_path)) is True
            assert config_path.exists()

            loaded = load_settings(str(config_path))
            assert loaded.default_model == "claude-3-5-sonnet"
            assert loaded.default_output_dir == "/tmp/output"

    def test_load_nonexistent_returns_default(self):
        """测试加载不存在的配置文件返回默认值"""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "nonexistent.json"
            settings = load_settings(str(config_path))

            assert settings.default_model == "gpt-4o"
            assert settings.openai_api_key is None

    def test_reset_settings(self):
        """测试重置配置"""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "settings.json"

            settings = UserSettings(default_model="test-model")
            save_settings(settings, str(config_path))
            assert config_path.exists()

            reset_settings(str(config_path))
            # reset 后文件被删除，load 会返回默认值
            loaded = load_settings(str(config_path))
            assert loaded.default_model == "gpt-4o"


class TestEncryption:
    """加密功能测试"""

    def test_encrypt_decrypt_roundtrip(self):
        """测试加密解密往返"""
        original = "sk-test-12345678"
        encrypted = _encrypt_value(original)
        decrypted = _decrypt_value(encrypted)
        assert decrypted == original

    def test_encrypted_value_starts_with_enc_prefix(self):
        """测试加密后的值以 ENC: 开头"""
        encrypted = _encrypt_value("test-value")
        assert encrypted.startswith("ENC:")

    def test_decrypt_non_encrypted_returns_same(self):
        """测试解密非加密值返回原值"""
        original = "plain-text-value"
        result = _decrypt_value(original)
        assert result == original


class TestGetSettingsInfo:
    """get_settings_info 测试"""

    def test_get_settings_info_returns_summary(self):
        """测试获取配置摘要"""
        with tempfile.TemporaryDirectory():
            info = get_settings_info()

            assert "config_path" in info
            assert "exists" in info
            assert "has_openai_key" in info
            assert "has_anthropic_key" in info
            assert "default_model" in info
