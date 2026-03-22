"""用户配置持久化模块 - 支持 JSON 配置文件和 API key 加密存储"""
import os
import json
import base64
import secrets
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional, Dict, Any, List
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


# 存储目录
SETTINGS_DIR = Path.home() / ".hospital_accreditation"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"
ENCRYPTION_KEY_FILE = SETTINGS_DIR / ".key"


def _get_settings_dir() -> Path:
    """确保设置目录存在"""
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    return SETTINGS_DIR


def _generate_encryption_key() -> bytes:
    """生成 Fernet 加密密钥（基于用户机器特征）"""
    # 使用用户 home 路径作为 salt，确保同一机器生成相同密钥
    salt = b"hospital_accreditation_v1_" + str(SETTINGS_DIR).encode()
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=480000,
    )
    key = base64.urlsafe_b64encode(kdf.derive(b"user_settings_key"))
    return key


def _get_fernet() -> Optional[Fernet]:
    """获取 Fernet 加密实例（如果启用加密）"""
    try:
        key = _generate_encryption_key()
        return Fernet(key)
    except Exception:
        return None


def _encrypt_value(value: str) -> str:
    """加密字符串值"""
    fernet = _get_fernet()
    if fernet is None:
        return value
    encrypted = fernet.encrypt(value.encode())
    return "ENC:" + base64.urlsafe_b64encode(encrypted).decode()


def _decrypt_value(value: str) -> str:
    """解密字符串值"""
    if not value.startswith("ENC:"):
        return value
    fernet = _get_fernet()
    if fernet is None:
        return value
    try:
        encrypted = base64.urlsafe_b64decode(value[4:])
        decrypted = fernet.decrypt(encrypted)
        return decrypted.decode()
    except Exception:
        return value


@dataclass
class UserSettings:
    """用户配置数据类"""
    # API keys（加密存储）
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None

    # LLM 模型配置
    default_model: str = "gpt-4o"
    default_provider: str = "openai"

    # 输出配置
    default_output_dir: str = "./output"
    default_report_format: str = "text"

    # 数据源配置
    default_source_type: str = "csv"
    default_file_path: Optional[str] = None
    default_sheet_name: Optional[str] = None

    # 加密开关
    encryption_enabled: bool = True

    # 最近使用的配置
    recent_dimensions: List[str] = field(default_factory=list)
    recent_data_files: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（API key 加密存储）"""
        result = {}
        for key, value in asdict(self).items():
            if key.endswith("_api_key") and value:
                result[key] = _encrypt_value(value)
            else:
                result[key] = value
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserSettings":
        """从字典加载（API key 解密）"""
        decrypted = {}
        for key, value in data.items():
            if key.endswith("_api_key") and value and isinstance(value, str) and value.startswith("ENC:"):
                decrypted[key] = _decrypt_value(value)
            else:
                decrypted[key] = value

        # 设置默认值
        defaults = {
            "openai_api_key": None,
            "anthropic_api_key": None,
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

        for k, v in defaults.items():
            if k not in decrypted:
                decrypted[k] = v

        return cls(**{k: v for k, v in decrypted.items() if k in cls.__annotations__})

    def add_recent_dimension(self, dimension: str):
        """添加最近使用的维度"""
        if dimension in self.recent_dimensions:
            self.recent_dimensions.remove(dimension)
        self.recent_dimensions.insert(0, dimension)
        if len(self.recent_dimensions) > 10:
            self.recent_dimensions = self.recent_dimensions[:10]

    def add_recent_data_file(self, file_path: str):
        """添加最近使用的数据文件"""
        if file_path in self.recent_data_files:
            self.recent_data_files.remove(file_path)
        self.recent_data_files.insert(0, file_path)
        if len(self.recent_data_files) > 10:
            self.recent_data_files = self.recent_data_files[:10]


def load_settings(config_path: Optional[str] = None) -> UserSettings:
    """加载用户配置

    Args:
        config_path: 可选的配置文件路径，默认使用 ~/.hospital_accreditation/settings.json

    Returns:
        UserSettings 实例
    """
    if config_path:
        path = Path(config_path)
    else:
        path = SETTINGS_FILE

    if not path.exists():
        return UserSettings()

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return UserSettings.from_dict(data)
    except (json.JSONDecodeError, Exception):
        return UserSettings()


def save_settings(settings: UserSettings, config_path: Optional[str] = None) -> bool:
    """保存用户配置

    Args:
        settings: UserSettings 实例
        config_path: 可选的配置文件路径，默认使用 ~/.hospital_accreditation/settings.json

    Returns:
        是否保存成功
    """
    if config_path:
        path = Path(config_path)
        path.parent.mkdir(parents=True, exist_ok=True)
    else:
        path = SETTINGS_FILE
        _get_settings_dir()

    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(settings.to_dict(), f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def reset_settings(config_path: Optional[str] = None) -> bool:
    """重置配置为默认值"""
    if config_path:
        path = Path(config_path)
    else:
        path = SETTINGS_FILE

    if path.exists():
        try:
            path.unlink()
            return True
        except Exception:
            return False
    return True


def get_settings_info() -> Dict[str, Any]:
    """获取配置信息摘要（不包含敏感数据）"""
    settings = load_settings()
    return {
        "config_path": str(SETTINGS_FILE),
        "exists": SETTINGS_FILE.exists(),
        "has_openai_key": bool(settings.openai_api_key),
        "has_anthropic_key": bool(settings.anthropic_api_key),
        "default_model": settings.default_model,
        "default_provider": settings.default_provider,
        "recent_dimensions_count": len(settings.recent_dimensions),
        "recent_files_count": len(settings.recent_data_files),
    }
