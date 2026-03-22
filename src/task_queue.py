"""异步任务队列 - 支持长时间生成任务的异步处理"""
import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, Optional, List
from concurrent.futures import ThreadPoolExecutor, Future
import time

logger = logging.getLogger(__name__)


class TaskStatus(str, Enum):
    """任务状态枚举"""
    PENDING = "pending"       # 等待中
    RUNNING = "running"        # 执行中
    COMPLETED = "completed"    # 已完成
    FAILED = "failed"         # 执行失败
    CANCELLED = "cancelled"    # 已取消


@dataclass
class TaskInfo:
    """任务信息"""
    task_id: str
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Any = None
    error: Optional[str] = None
    progress: float = 0.0  # 0.0 - 1.0
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "task_id": self.task_id,
            "status": self.status.value,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "result": self.result,
            "error": self.error,
            "progress": self.progress,
            "description": self.description,
        }


class InMemoryTaskQueue:
    """
    内存任务队列 - 使用 threading 实现简单的异步任务管理

    支持功能：
    - 提交任务并获取 task_id
    - 查询任务状态
    - 取消任务
    - 获取任务结果
    - 进度回调
    """

    def __init__(self, max_workers: int = 4):
        """
        初始化任务队列

        Args:
            max_workers: 最大并发任务数
        """
        self._tasks: Dict[str, TaskInfo] = {}
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._futures: Dict[str, Future] = {}

    def submit_task(
        self,
        generator_func: Callable,
        callback: Optional[Callable] = None,
        description: str = ""
    ) -> str:
        """
        提交任务到队列

        Args:
            generator_func: 生成器函数，执行耗时操作
            callback: 完成后回调函数 (result, error) -> None
            description: 任务描述

        Returns:
            task_id: 任务ID
        """
        task_id = str(uuid.uuid4())

        with self._lock:
            task_info = TaskInfo(
                task_id=task_id,
                description=description or f"Task {task_id[:8]}",
            )
            self._tasks[task_id] = task_info

        def _run_task():
            """内部任务执行函数"""
            task = self._tasks.get(task_id)
            if task is None:
                return

            task.status = TaskStatus.RUNNING
            task.started_at = datetime.now()
            logger.info(f"Task {task_id} started: {task.description}")

            try:
                # 执行生成器函数
                if callback:
                    # 如果有回调，执行并传递结果
                    result = generator_func()
                    task.result = result
                    task.status = TaskStatus.COMPLETED
                    task.completed_at = datetime.now()
                    task.progress = 1.0
                    callback(result, None)
                else:
                    # 无回调，直接执行
                    result = generator_func()
                    task.result = result
                    task.status = TaskStatus.COMPLETED
                    task.completed_at = datetime.now()
                    task.progress = 1.0

                logger.info(f"Task {task_id} completed successfully")

            except Exception as e:
                task.status = TaskStatus.FAILED
                task.error = str(e)
                task.completed_at = datetime.now()
                logger.error(f"Task {task_id} failed: {e}")

                if callback:
                    try:
                        callback(None, str(e))
                    except Exception as callback_error:
                        logger.error(f"Callback error: {callback_error}")

        # 提交任务到线程池
        future = self._executor.submit(_run_task)
        self._futures[task_id] = future

        logger.info(f"Task {task_id} submitted: {description}")
        return task_id

    def get_task_status(self, task_id: str) -> str:
        """
        获取任务状态

        Args:
            task_id: 任务ID

        Returns:
            status: 任务状态字符串
        """
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return TaskStatus.FAILED.value

            # 检查 futures 中任务是否完成
            future = self._futures.get(task_id)
            if future:
                if future.done():
                    if task.status == TaskStatus.RUNNING:
                        # 任务在 futures 中已完成但状态未更新
                        if task.error:
                            task.status = TaskStatus.FAILED
                        else:
                            task.status = TaskStatus.COMPLETED
                        task.completed_at = datetime.now()

            return task.status.value

    def get_task_info(self, task_id: str) -> Optional[Dict[str, Any]]:
        """
        获取任务详细信息

        Args:
            task_id: 任务ID

        Returns:
            task_info: 任务信息字典，不存在则返回 None
        """
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return None

            # 检查 futures 中任务状态
            future = self._futures.get(task_id)
            if future and future.done():
                if task.status == TaskStatus.RUNNING:
                    if task.error:
                        task.status = TaskStatus.FAILED
                    else:
                        task.status = TaskStatus.COMPLETED
                    task.completed_at = datetime.now()

            return task.to_dict()

    def cancel_task(self, task_id: str) -> bool:
        """
        取消任务

        Args:
            task_id: 任务ID

        Returns:
            success: 是否成功取消
        """
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return False

            future = self._futures.get(task_id)
            if future and not future.done():
                cancelled = future.cancel()
                if cancelled:
                    task.status = TaskStatus.CANCELLED
                    task.completed_at = datetime.now()
                    logger.info(f"Task {task_id} cancelled")
                    return True

            # 如果任务已完成或无法取消，返回 False
            if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
                return False

            return False

    def get_task_result(self, task_id: str) -> Any:
        """
        获取任务结果

        Args:
            task_id: 任务ID

        Returns:
            result: 任务结果，不存在则返回 None
        """
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return None

            if task.status == TaskStatus.COMPLETED:
                return task.result
            elif task.status == TaskStatus.FAILED:
                raise Exception(task.error or "Task failed")
            else:
                return None

    def list_tasks(self, status: Optional[TaskStatus] = None) -> List[Dict[str, Any]]:
        """
        列出任务

        Args:
            status: 按状态过滤（可选）

        Returns:
            tasks: 任务列表
        """
        with self._lock:
            tasks = list(self._tasks.values())

            if status:
                tasks = [t for t in tasks if t.status == status]

            return [t.to_dict() for t in tasks]

    def update_progress(self, task_id: str, progress: float) -> bool:
        """
        更新任务进度（供外部调用）

        Args:
            task_id: 任务ID
            progress: 进度 0.0 - 1.0

        Returns:
            success: 是否成功
        """
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return False

            task.progress = max(0.0, min(1.0, progress))
            return True

    def shutdown(self, wait: bool = True):
        """
        关闭任务队列

        Args:
            wait: 是否等待所有任务完成
        """
        logger.info("Shutting down task queue...")
        self._executor.shutdown(wait=wait)
        logger.info("Task queue shut down")

    def __del__(self):
        """析构时确保关闭"""
        try:
            self._executor.shutdown(wait=False)
        except Exception:
            pass


# 全局任务队列实例
_global_task_queue: Optional[InMemoryTaskQueue] = None
_task_queue_lock = threading.Lock()


def get_task_queue() -> InMemoryTaskQueue:
    """获取全局任务队列实例"""
    global _global_task_queue
    with _task_queue_lock:
        if _global_task_queue is None:
            _global_task_queue = InMemoryTaskQueue(max_workers=4)
        return _global_task_queue


def submit_task(
    generator_func: Callable,
    callback: Optional[Callable] = None,
    description: str = ""
) -> str:
    """
    提交任务（全局队列）

    Args:
        generator_func: 生成器函数
        callback: 完成后回调
        description: 任务描述

    Returns:
        task_id: 任务ID
    """
    return get_task_queue().submit_task(generator_func, callback, description)


def get_task_status(task_id: str) -> str:
    """
    获取任务状态（全局队列）

    Args:
        task_id: 任务ID

    Returns:
        status: 任务状态
    """
    return get_task_queue().get_task_status(task_id)


def get_task_info(task_id: str) -> Optional[Dict[str, Any]]:
    """
    获取任务详细信息（全局队列）

    Args:
        task_id: 任务ID

    Returns:
        task_info: 任务信息
    """
    return get_task_queue().get_task_info(task_id)


def cancel_task(task_id: str) -> bool:
    """
    取消任务（全局队列）

    Args:
        task_id: 任务ID

    Returns:
        success: 是否成功取消
    """
    return get_task_queue().cancel_task(task_id)


def update_task_progress(task_id: str, progress: float) -> bool:
    """
    更新任务进度（全局队列）

    Args:
        task_id: 任务ID
        progress: 进度 0.0 - 1.0

    Returns:
        success: 是否成功
    """
    return get_task_queue().update_progress(task_id, progress)


def list_tasks(status: Optional[TaskStatus] = None) -> List[Dict[str, Any]]:
    """
    列出任务（全局队列）

    Args:
        status: 按状态过滤

    Returns:
        tasks: 任务列表
    """
    return get_task_queue().list_tasks(status)
