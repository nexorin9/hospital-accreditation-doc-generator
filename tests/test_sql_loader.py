"""SQL Loader 单元测试"""
import pytest
import sqlite3
import pandas as pd
from pathlib import Path
import sys

# 确保正确导入
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.sql_loader import (
    SQLLoader, SQLError, create_sample_tables
)


@pytest.fixture
def memory_db():
    """创建内存数据库连接（带示例数据）"""
    conn = sqlite3.connect(':memory:')
    create_sample_tables(conn)
    yield conn
    conn.close()


@pytest.fixture
def sql_loader(memory_db):
    """创建 SQLLoader 实例（使用内存数据库）"""
    loader = SQLLoader()
    loader._connection = memory_db
    return loader


class TestSQLLoader:
    """SQLLoader 测试类"""

    def test_connect_with_memory_database(self):
        """测试连接内存数据库"""
        loader = SQLLoader()
        loader.connect()
        assert loader._connection is not None
        loader.disconnect()

    def test_connect_with_connection_string(self, tmp_path):
        """测试使用连接字符串创建数据库文件"""
        db_path = tmp_path / "test.db"
        loader = SQLLoader(connection_string=f"sqlite:///{db_path}")
        loader.connect()
        assert loader._connection is not None
        loader.disconnect()
        assert db_path.exists()

    def test_disconnect(self):
        """测试断开连接"""
        loader = SQLLoader()
        loader.connect()
        assert loader._connection is not None
        loader.disconnect()
        assert loader._connection is None

    def test_execute_query(self, sql_loader):
        """测试执行查询"""
        query = "SELECT * FROM medical_quality_indicators WHERE department = '内科'"
        df = sql_loader.execute_query(query)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 1
        assert df.iloc[0]['department'] == '内科'

    def test_execute_query_with_params(self, sql_loader):
        """测试带参数的查询"""
        query = "SELECT * FROM medical_quality_indicators WHERE department = ?"
        df = sql_loader.execute_query(query, params=('外科',))
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 1
        assert df.iloc[0]['department'] == '外科'

    def test_execute_query_without_connect(self):
        """测试未建立连接时查询应抛出异常"""
        loader = SQLLoader()
        with pytest.raises(SQLError, match="请先调用 connect"):
            loader.execute_query("SELECT 1")

    def test_get_medical_quality_indicators(self, sql_loader):
        """测试获取医疗质量指标"""
        df = sql_loader.get_medical_quality_indicators()
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 5  # 5个科室
        expected_columns = ['科室', '平均住院日', '药占比', '手术量', '死亡率', '再入院率', '感染率']
        for col in expected_columns:
            assert col in df.columns

    def test_get_nursing_indicators(self, sql_loader):
        """测试获取护理质量指标"""
        df = sql_loader.get_nursing_indicators()
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 5
        expected_columns = ['科室', '床护比', '翻身率', '导尿管相关感染率', '压疮发生率', '跌倒发生率', '护理满意度']
        for col in expected_columns:
            assert col in df.columns

    def test_get_infection_control_indicators(self, sql_loader):
        """测试获取院感控制指标"""
        df = sql_loader.get_infection_control_indicators()
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 5
        expected_columns = ['科室', '院感发生率', '手卫生依从性', '多重耐药菌感染率', '抗生素使用率', '灭菌合格率', '隔离措施依从性']
        for col in expected_columns:
            assert col in df.columns

    def test_get_medical_safety_indicators(self, sql_loader):
        """测试获取医疗安全管理指标"""
        df = sql_loader.get_medical_safety_indicators()
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 5
        expected_columns = ['科室', '不良事件报告率', '非计划再手术率', '严重不良事件率', '隐患报告率', '安全检查依从率']
        for col in expected_columns:
            assert col in df.columns

    def test_list_tables(self, sql_loader):
        """测试列出所有表"""
        tables = sql_loader.list_tables()
        assert isinstance(tables, list)
        assert 'medical_quality_indicators' in tables
        assert 'nursing_indicators' in tables
        assert 'infection_control_indicators' in tables
        assert 'medical_safety_indicators' in tables

    def test_get_table_schema(self, sql_loader):
        """测试获取表结构"""
        schema = sql_loader.get_table_schema('medical_quality_indicators')
        assert isinstance(schema, list)
        assert len(schema) > 0
        # 检查 id 列是主键
        id_col = next((col for col in schema if col['name'] == 'id'), None)
        assert id_col is not None
        assert id_col['primary_key'] == 1

    def test_context_manager(self):
        """测试上下文管理器"""
        with SQLLoader() as loader:
            assert loader._connection is not None
        # 退出后应自动关闭
        assert loader._connection is None

    def test_execute_script(self, tmp_path):
        """测试执行 SQL 脚本"""
        db_path = tmp_path / "test_script.db"
        conn = sqlite3.connect(str(db_path))
        loader = SQLLoader()
        loader._connection = conn

        script = """
        CREATE TABLE test_table (
            id INTEGER PRIMARY KEY,
            name TEXT
        );
        INSERT INTO test_table (name) VALUES ('test1');
        INSERT INTO test_table (name) VALUES ('test2');
        """
        loader.execute_script(script)

        # 验证脚本执行成功
        result = loader.execute_query("SELECT * FROM test_table")
        assert len(result) == 2
        conn.close()


class TestCreateSampleTables:
    """示例表创建测试"""

    def test_create_sample_tables(self):
        """测试创建示例表"""
        conn = sqlite3.connect(':memory:')
        create_sample_tables(conn)

        cursor = conn.cursor()
        # 验证表已创建
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        assert 'medical_quality_indicators' in tables
        assert 'nursing_indicators' in tables
        assert 'infection_control_indicators' in tables
        assert 'medical_safety_indicators' in tables

        # 验证数据已插入
        cursor.execute("SELECT COUNT(*) FROM medical_quality_indicators")
        count = cursor.fetchone()[0]
        assert count == 5

        conn.close()

    def test_sample_data_values(self):
        """测试示例数据值是否合理"""
        conn = sqlite3.connect(':memory:')
        create_sample_tables(conn)
        loader = SQLLoader()
        loader._connection = conn

        # 检查医疗质量指标
        df = loader.get_medical_quality_indicators()
        internal_med = df[df['科室'] == '内科'].iloc[0]
        # 平均住院日应在合理范围 (1-30天)
        assert 1 <= internal_med['平均住院日'] <= 30
        # 药占比应在 0-1 之间
        assert 0 <= internal_med['药占比'] <= 1
        # 手术量应为非负整数
        assert internal_med['手术量'] >= 0

        conn.close()


class TestSQLError:
    """SQLError 异常测试"""

    def test_sql_error_message(self):
        """测试 SQLError 异常消息"""
        error = SQLError("测试错误消息")
        assert str(error) == "测试错误消息"
        assert isinstance(error, Exception)
