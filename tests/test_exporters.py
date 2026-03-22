"""exporters 模块的单元测试"""
import os
import sys
import json
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from src.exporters import (
    export_to_txt,
    export_to_markdown,
    export_to_docx,
    export_combined_report,
    export_by_extension,
    get_available_formats,
    ExportError,
)
from src.verification_engine import VerificationResult, IndicatorType


# =============================================================================
# 测试数据
# =============================================================================

SAMPLE_DOCUMENT = """# 医院等级评审材料

---

## 医疗质量

本月平均住院日为 7.5 天，较上月下降 0.3 天。
药占比为 28.5%，符合标准要求。
手术量为 1250 例，其中三级手术占比 45%。

---

## 护理管理

床护比为 1:0.6，符合标准。
院内感染发生率为 1.2%。
"""


@pytest.fixture
def temp_dir():
    """创建临时目录用于测试"""
    with tempfile.TemporaryDirectory() as td:
        yield Path(td)


@pytest.fixture
def sample_verification_results():
    """创建样例校验结果"""
    return [
        VerificationResult(
            indicator_name="平均住院日",
            text_value=7.5,
            source_value=7.5,
            deviation_rate=0.0,
            is_consistent=True,
            text_excerpt="本月平均住院日为 7.5 天",
            indicator_type=IndicatorType.ABSOLUTE,
        ),
        VerificationResult(
            indicator_name="药占比",
            text_value=28.5,
            source_value=30.0,
            deviation_rate=0.05,
            is_consistent=False,
            text_excerpt="药占比为 28.5%",
            indicator_type=IndicatorType.PERCENTAGE,
        ),
        VerificationResult(
            indicator_name="手术量",
            text_value=1250,
            source_value=1250,
            deviation_rate=0.0,
            is_consistent=True,
            text_excerpt="手术量为 1250 例",
            indicator_type=IndicatorType.ABSOLUTE,
        ),
    ]


# =============================================================================
# export_to_txt 测试
# =============================================================================

class TestExportToTxt:
    """export_to_txt 测试"""

    def test_export_simple_document(self, temp_dir):
        """测试导出简单文档"""
        content = "这是一个测试文档。"
        output_path = temp_dir / "output.txt"

        export_to_txt(content, output_path)

        assert output_path.exists()
        with open(output_path, 'r', encoding='utf-8') as f:
            assert f.read() == content

    def test_export_empty_content_raises_error(self, temp_dir):
        """测试空内容抛出错误"""
        with pytest.raises(ExportError, match="文档内容为空"):
            export_to_txt("", temp_dir / "output.txt")

    def test_export_creates_parent_directories(self, temp_dir):
        """测试自动创建父目录"""
        content = "测试内容"
        output_path = temp_dir / "subdir1" / "subdir2" / "output.txt"

        export_to_txt(content, output_path)

        assert output_path.exists()

    def test_export_unicode_content(self, temp_dir):
        """测试导出 Unicode 内容（中文）"""
        content = "医院等级评审材料 - 测试文档"
        output_path = temp_dir / "unicode.txt"

        export_to_txt(content, output_path)

        assert output_path.exists()
        with open(output_path, 'r', encoding='utf-8') as f:
            assert f.read() == content


# =============================================================================
# export_to_markdown 测试
# =============================================================================

class TestExportToMarkdown:
    """export_to_markdown 测试"""

    def test_export_markdown_document(self, temp_dir):
        """测试导出 Markdown 文档"""
        content = "# 标题\n\n这是内容。"
        output_path = temp_dir / "output.md"

        export_to_markdown(content, output_path)

        assert output_path.exists()
        with open(output_path, 'r', encoding='utf-8') as f:
            assert f.read() == content

    def test_export_empty_content_raises_error(self, temp_dir):
        """测试空内容抛出错误"""
        with pytest.raises(ExportError, match="文档内容为空"):
            export_to_markdown("", temp_dir / "output.md")


# =============================================================================
# export_to_docx 测试
# =============================================================================

class TestExportToDocx:
    """export_to_docx 测试"""

    def test_export_docx_document(self, temp_dir):
        """测试导出 Word 文档"""
        content = "# 主标题\n\n## 章节一\n\n这是内容。"
        output_path = temp_dir / "output.docx"

        export_to_docx(content, output_path)

        assert output_path.exists()
        # 验证是有效的 ZIP 文件（DOCX 格式）
        with open(output_path, 'rb') as f:
            header = f.read(4)
            assert header[:2] == b'PK'  # ZIP 文件签名

    def test_docx_with_chinese_content(self, temp_dir):
        """测试导出包含中文的 Word 文档"""
        content = SAMPLE_DOCUMENT
        output_path = temp_dir / "chinese.docx"

        export_to_docx(content, output_path)

        assert output_path.exists()

    def test_docx_list_handling(self, temp_dir):
        """测试 Word 文档中的列表处理"""
        content = """# 测试列表

- 项目一
- 项目二
- 项目三

1. 数字一
2. 数字二
"""
        output_path = temp_dir / "list.docx"

        export_to_docx(content, output_path)

        assert output_path.exists()


# =============================================================================
# export_combined_report 测试
# =============================================================================

class TestExportCombinedReport:
    """export_combined_report 测试"""

    def test_export_combined_with_both(self, temp_dir, sample_verification_results):
        """测试导出包含文档和校验结果的综合报告"""
        output_path = temp_dir / "combined.txt"

        export_combined_report(
            SAMPLE_DOCUMENT,
            sample_verification_results,
            output_path,
            include_document=True,
            include_verification=True
        )

        assert output_path.exists()
        with open(output_path, 'r', encoding='utf-8') as f:
            content = f.read()
            assert "生成的评审文档" in content
            assert "校验报告" in content
            assert "平均住院日" in content

    def test_export_combined_document_only(self, temp_dir, sample_verification_results):
        """测试只导出文档部分"""
        output_path = temp_dir / "doc_only.txt"

        export_combined_report(
            SAMPLE_DOCUMENT,
            sample_verification_results,
            output_path,
            include_document=True,
            include_verification=False
        )

        assert output_path.exists()
        with open(output_path, 'r', encoding='utf-8') as f:
            content = f.read()
            assert "生成的评审文档" in content
            assert "校验报告" not in content

    def test_export_combined_docx_format(self, temp_dir, sample_verification_results):
        """测试导出 DOCX 格式的综合报告"""
        output_path = temp_dir / "combined.docx"

        export_combined_report(
            SAMPLE_DOCUMENT,
            sample_verification_results,
            output_path,
            include_document=True,
            include_verification=True
        )

        assert output_path.exists()
        with open(output_path, 'rb') as f:
            header = f.read(4)
            assert header[:2] == b'PK'


# =============================================================================
# export_by_extension 测试
# =============================================================================

class TestExportByExtension:
    """export_by_extension 测试"""

    def test_export_txt_by_extension(self, temp_dir):
        """测试根据扩展名导出 TXT"""
        content = "测试内容"
        output_path = temp_dir / "output.txt"

        export_by_extension(content, output_path)

        assert output_path.exists()

    def test_export_md_by_extension(self, temp_dir):
        """测试根据扩展名导出 MD"""
        content = "# 标题"
        output_path = temp_dir / "output.md"

        export_by_extension(content, output_path)

        assert output_path.exists()

    def test_export_docx_by_extension(self, temp_dir):
        """测试根据扩展名导出 DOCX"""
        content = "# 标题"
        output_path = temp_dir / "output.docx"

        export_by_extension(content, output_path)

        assert output_path.exists()

    def test_unsupported_extension_raises_error(self, temp_dir):
        """测试不支持的扩展名抛出错误"""
        with pytest.raises(ExportError, match="不支持的导出格式"):
            export_by_extension("内容", temp_dir / "output.xyz")


# =============================================================================
# get_available_formats 测试
# =============================================================================

class TestGetAvailableFormats:
    """get_available_formats 测试"""

    def test_returns_list(self):
        """测试返回格式列表"""
        formats = get_available_formats()
        assert isinstance(formats, list)
        assert 'txt' in formats
        assert 'md' in formats

    def test_docx_included_when_available(self):
        """测试 DOCX 在可用格式中"""
        formats = get_available_formats()
        # python-docx 已安装，应该包含 docx
        assert 'docx' in formats


# =============================================================================
# 集成测试
# =============================================================================

class TestExporterIntegration:
    """导出器集成测试"""

    def test_full_export_workflow(self, temp_dir):
        """测试完整的导出工作流"""
        # 生成文档
        doc = SAMPLE_DOCUMENT

        # 导出为多种格式
        txt_path = temp_dir / "document.txt"
        md_path = temp_dir / "document.md"
        docx_path = temp_dir / "document.docx"

        export_by_extension(doc, txt_path)
        export_by_extension(doc, md_path)
        export_by_extension(doc, docx_path)

        # 验证所有文件都存在
        assert txt_path.exists()
        assert md_path.exists()
        assert docx_path.exists()

        # 验证内容正确
        with open(txt_path, 'r', encoding='utf-8') as f:
            assert f.read() == doc

        with open(md_path, 'r', encoding='utf-8') as f:
            assert f.read() == doc
