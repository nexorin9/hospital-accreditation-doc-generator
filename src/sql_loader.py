"""SQL 数据源读取模块"""
import sqlite3
import pandas as pd
from typing import Optional, List, Dict, Any
from dataclasses import dataclass


class SQLError(Exception):
    """SQL 数据源错误"""
    pass


@dataclass
class SQLLoader:
    """SQL 数据加载器

    支持从 SQL 数据库读取 HIS 指标数据。
    使用 SQLite 内存数据库进行测试，生产环境支持 PostgreSQL/MySQL 等。
    """
    connection_string: Optional[str] = None
    _connection: Optional[sqlite3.Connection] = None

    def connect(self) -> None:
        """建立数据库连接

        Raises:
            SQLError: 连接失败
        """
        try:
            if self.connection_string:
                # 生产环境使用真实连接字符串
                # 支持 postgresql://, mysql://, sqlite:// 等格式
                if self.connection_string.startswith('sqlite'):
                    db_path = self.connection_string.replace('sqlite:///', '')
                    self._connection = sqlite3.connect(db_path)
                else:
                    # 其他数据库使用 sqlalchemy（如果可用）
                    try:
                        import sqlalchemy
                        engine = sqlalchemy.create_engine(self.connection_string)
                        self._connection = engine.connect()
                    except ImportError:
                        raise SQLError("请安装 sqlalchemy 以支持非 SQLite 数据库")
            else:
                # 默认创建内存数据库连接
                self._connection = sqlite3.connect(':memory:')
        except Exception as e:
            raise SQLError(f"数据库连接失败: {e}")

    def disconnect(self) -> None:
        """关闭数据库连接"""
        if self._connection:
            try:
                self._connection.close()
            except Exception:
                pass
            finally:
                self._connection = None

    def execute_query(self, query: str, params: tuple = ()) -> pd.DataFrame:
        """执行 SQL 查询并返回 DataFrame

        Args:
            query: SQL 查询语句
            params: 查询参数（元组）

        Returns:
            pd.DataFrame: 查询结果

        Raises:
            SQLError: 查询执行失败
        """
        if self._connection is None:
            raise SQLError("请先调用 connect() 建立连接")

        try:
            df = pd.read_sql_query(query, self._connection, params=params)
            return df
        except Exception as e:
            raise SQLError(f"SQL 查询执行失败: {e}")

    def execute_script(self, script: str) -> None:
        """执行 SQL 脚本（多条语句）

        Args:
            script: SQL 脚本内容

        Raises:
            SQLError: 脚本执行失败
        """
        if self._connection is None:
            raise SQLError("请先调用 connect() 建立连接")

        try:
            self._connection.executescript(script)
        except Exception as e:
            raise SQLError(f"SQL 脚本执行失败: {e}")

    def get_medical_quality_indicators(self) -> pd.DataFrame:
        """获取医疗质量指标

        包括：平均住院日、药占比、手术量、死亡率等

        Returns:
            pd.DataFrame: 医疗质量指标数据
        """
        query = """
        SELECT
            department AS 科室,
            avg_length_of_stay AS 平均住院日,
            drug_cost_ratio AS 药占比,
            surgery_count AS 手术量,
            mortality_rate AS 死亡率,
            readmission_rate AS 再入院率,
            infection_rate AS 感染率
        FROM medical_quality_indicators
        """
        return self.execute_query(query)

    def get_nursing_indicators(self) -> pd.DataFrame:
        """获取护理质量指标

        包括：床护比、翻身率、导尿管相关感染等

        Returns:
            pd.DataFrame: 护理质量指标数据
        """
        query = """
        SELECT
            department AS 科室,
            bed_nurse_ratio AS 床护比,
            turning_rate AS 翻身率,
            catheter_associated_uti_rate AS 导尿管相关感染率,
            pressure_ulcer_rate AS 压疮发生率,
            fall_rate AS 跌倒发生率,
            nursing_satisfaction AS 护理满意度
        FROM nursing_indicators
        """
        return self.execute_query(query)

    def get_infection_control_indicators(self) -> pd.DataFrame:
        """获取院感控制指标

        包括：院感发生率、手卫生依从性、多重耐药菌感染率等

        Returns:
            pd.DataFrame: 院感控制指标数据
        """
        query = """
        SELECT
            department AS 科室,
            infection_rate AS 院感发生率,
            hand_hygiene_compliance AS 手卫生依从性,
            mdro_inflection_rate AS 多重耐药菌感染率,
            antibiotic_use_rate AS 抗生素使用率,
            sterilization_pass_rate AS 灭菌合格率,
            isolation_compliance AS 隔离措施依从性
        FROM infection_control_indicators
        """
        return self.execute_query(query)

    def get_medical_safety_indicators(self) -> pd.DataFrame:
        """获取医疗安全管理指标

        包括：不良事件报告率、非计划再手术率等

        Returns:
            pd.DataFrame: 医疗安全管理指标数据
        """
        query = """
        SELECT
            department AS 科室,
            adverse_event_report_rate AS 不良事件报告率,
            unplanned_reoperation_rate AS 非计划再手术率,
            severe_adverse_event_rate AS 严重不良事件率,
            near_miss_report_rate AS 隐患报告率,
            safety_check_compliance AS 安全检查依从率
        FROM medical_safety_indicators
        """
        return self.execute_query(query)

    def list_tables(self) -> List[str]:
        """列出数据库中的所有表

        Returns:
            List[str]: 表名列表
        """
        if self._connection is None:
            raise SQLError("请先调用 connect() 建立连接")

        query = "SELECT name FROM sqlite_master WHERE type='table'"
        df = self.execute_query(query)
        return df['name'].tolist() if 'name' in df.columns else []

    def get_table_schema(self, table_name: str) -> List[Dict[str, Any]]:
        """获取表结构信息

        Args:
            table_name: 表名

        Returns:
            List[Dict]: 列信息列表
        """
        if self._connection is None:
            raise SQLError("请先调用 connect() 建立连接")

        cursor = self._connection.cursor()
        cursor.execute(f"PRAGMA table_info({table_name})")
        columns = cursor.fetchall()
        return [
            {
                'cid': col[0],
                'name': col[1],
                'type': col[2],
                'notnull': col[3],
                'default_value': col[4],
                'primary_key': col[5]
            }
            for col in columns
        ]

    def __enter__(self):
        """上下文管理器入口"""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器出口"""
        self.disconnect()
        return False


def create_sample_tables(connection: sqlite3.Connection) -> None:
    """创建示例数据表并插入测试数据

    用于测试和演示目的。

    Args:
        connection: SQLite 数据库连接
    """
    cursor = connection.cursor()

    # 医疗质量指标表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS medical_quality_indicators (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            department TEXT NOT NULL,
            avg_length_of_stay REAL,
            drug_cost_ratio REAL,
            surgery_count INTEGER,
            mortality_rate REAL,
            readmission_rate REAL,
            infection_rate REAL
        )
    """)

    # 护理质量指标表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS nursing_indicators (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            department TEXT NOT NULL,
            bed_nurse_ratio REAL,
            turning_rate REAL,
            catheter_associated_uti_rate REAL,
            pressure_ulcer_rate REAL,
            fall_rate REAL,
            nursing_satisfaction REAL
        )
    """)

    # 院感控制指标表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS infection_control_indicators (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            department TEXT NOT NULL,
            infection_rate REAL,
            hand_hygiene_compliance REAL,
            mdro_inflection_rate REAL,
            antibiotic_use_rate REAL,
            sterilization_pass_rate REAL,
            isolation_compliance REAL
        )
    """)

    # 医疗安全管理指标表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS medical_safety_indicators (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            department TEXT NOT NULL,
            adverse_event_report_rate REAL,
            unplanned_reoperation_rate REAL,
            severe_adverse_event_rate REAL,
            near_miss_report_rate REAL,
            safety_check_compliance REAL
        )
    """)

    # 插入医疗质量示例数据
    medical_data = [
        ('内科', 8.5, 0.32, 1200, 0.015, 0.08, 0.012),
        ('外科', 7.2, 0.28, 2500, 0.022, 0.06, 0.018),
        ('妇产科', 5.8, 0.25, 1800, 0.008, 0.04, 0.005),
        ('儿科', 6.5, 0.35, 800, 0.012, 0.10, 0.015),
        ('ICU', 10.2, 0.38, 500, 0.085, 0.12, 0.045),
    ]
    cursor.executemany(
        "INSERT INTO medical_quality_indicators (department, avg_length_of_stay, drug_cost_ratio, surgery_count, mortality_rate, readmission_rate, infection_rate) VALUES (?, ?, ?, ?, ?, ?, ?)",
        medical_data
    )

    # 插入护理质量示例数据
    nursing_data = [
        ('内科', 0.45, 0.85, 0.015, 0.008, 0.005, 0.92),
        ('外科', 0.42, 0.88, 0.012, 0.006, 0.008, 0.95),
        ('妇产科', 0.55, 0.92, 0.008, 0.003, 0.002, 0.96),
        ('儿科', 0.38, 0.80, 0.018, 0.012, 0.006, 0.90),
        ('ICU', 0.65, 0.95, 0.025, 0.015, 0.010, 0.98),
    ]
    cursor.executemany(
        "INSERT INTO nursing_indicators (department, bed_nurse_ratio, turning_rate, catheter_associated_uti_rate, pressure_ulcer_rate, fall_rate, nursing_satisfaction) VALUES (?, ?, ?, ?, ?, ?, ?)",
        nursing_data
    )

    # 插入院感控制示例数据
    infection_data = [
        ('内科', 0.018, 0.78, 0.012, 0.52, 0.99, 0.85),
        ('外科', 0.022, 0.82, 0.015, 0.48, 0.99, 0.88),
        ('妇产科', 0.008, 0.90, 0.005, 0.35, 0.99, 0.92),
        ('儿科', 0.025, 0.75, 0.018, 0.55, 0.98, 0.80),
        ('ICU', 0.045, 0.88, 0.035, 0.62, 0.99, 0.90),
    ]
    cursor.executemany(
        "INSERT INTO infection_control_indicators (department, infection_rate, hand_hygiene_compliance, mdro_inflection_rate, antibiotic_use_rate, sterilization_pass_rate, isolation_compliance) VALUES (?, ?, ?, ?, ?, ?, ?)",
        infection_data
    )

    # 插入医疗安全管理示例数据
    safety_data = [
        ('内科', 0.85, 0.012, 0.003, 0.25, 0.95),
        ('外科', 0.88, 0.018, 0.005, 0.22, 0.96),
        ('妇产科', 0.92, 0.008, 0.002, 0.18, 0.98),
        ('儿科', 0.80, 0.015, 0.004, 0.28, 0.94),
        ('ICU', 0.95, 0.025, 0.010, 0.35, 0.99),
    ]
    cursor.executemany(
        "INSERT INTO medical_safety_indicators (department, adverse_event_report_rate, unplanned_reoperation_rate, severe_adverse_event_rate, near_miss_report_rate, safety_check_compliance) VALUES (?, ?, ?, ?, ?, ?)",
        safety_data
    )

    connection.commit()
