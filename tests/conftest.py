"""pytest 配置"""
import sys
from pathlib import Path

# 确保项目根目录的 src 能被正确导入（优先于其他 src 目录）
project_root = Path(__file__).parent.parent
# 将项目根目录放在 sys.path 最前面
sys.path.insert(0, str(project_root))
