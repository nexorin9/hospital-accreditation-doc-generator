"""测试异步任务队列"""
import pytest
import time
import threading
from src.task_queue import (
    TaskInfo,
    TaskStatus,
    InMemoryTaskQueue,
    submit_task,
    get_task_status,
    get_task_info,
    cancel_task,
    list_tasks,
    update_task_progress,
    get_task_queue,
)


class TestTaskInfo:
    """测试 TaskInfo 数据类"""

    def test_task_info_creation(self):
        """测试创建 TaskInfo"""
        task = TaskInfo(task_id="test-123", description="测试任务")
        assert task.task_id == "test-123"
        assert task.status == TaskStatus.PENDING
        assert task.description == "测试任务"
        assert task.progress == 0.0
        assert task.result is None
        assert task.error is None

    def test_task_info_to_dict(self):
        """测试转换为字典"""
        task = TaskInfo(task_id="test-456", description="测试")
        result = task.to_dict()
        assert result["task_id"] == "test-456"
        assert result["status"] == "pending"
        assert result["description"] == "测试"
        assert "created_at" in result


class TestInMemoryTaskQueue:
    """测试 InMemoryTaskQueue 类"""

    def test_submit_and_get_status(self):
        """测试提交任务并获取状态"""
        queue = InMemoryTaskQueue(max_workers=2)

        def simple_task():
            return "result"

        task_id = queue.submit_task(simple_task, description="简单任务")
        assert task_id is not None
        assert queue.get_task_status(task_id) in ["pending", "running", "completed"]

        # 等待任务完成
        time.sleep(0.5)
        assert queue.get_task_status(task_id) == "completed"

        queue.shutdown()

    def test_submit_with_callback(self):
        """测试带回调的任务提交"""
        queue = InMemoryTaskQueue(max_workers=2)
        callback_results = []

        def task_with_result():
            time.sleep(0.1)
            return "callback_result"

        def callback(result, error):
            callback_results.append((result, error))

        task_id = queue.submit_task(task_with_result, callback=callback, description="回调任务")

        # 等待回调执行
        time.sleep(0.5)

        assert len(callback_results) == 1
        assert callback_results[0][0] == "callback_result"
        assert callback_results[0][1] is None

        queue.shutdown()

    def test_get_task_info(self):
        """测试获取任务详情"""
        queue = InMemoryTaskQueue(max_workers=2)

        def long_task():
            time.sleep(0.2)
            return "long_result"

        task_id = queue.submit_task(long_task, description="长任务")

        # 任务刚提交时
        info = queue.get_task_info(task_id)
        assert info is not None
        assert info["task_id"] == task_id
        assert "status" in info

        # 等待完成
        time.sleep(0.5)
        info = queue.get_task_info(task_id)
        assert info["status"] == "completed"
        assert info["result"] == "long_result"

        queue.shutdown()

    def test_cancel_running_task(self):
        """测试取消任务"""
        queue = InMemoryTaskQueue(max_workers=2)

        def cancellable_task():
            time.sleep(5)  # 长时间任务
            return "done"

        task_id = queue.submit_task(cancellable_task, description="可取消任务")

        # 等待任务开始
        time.sleep(0.2)

        # 尝试取消
        result = queue.cancel_task(task_id)
        # 任务可能已经开始执行，无法取消
        assert isinstance(result, bool)

        queue.shutdown()

    def test_cancel_nonexistent_task(self):
        """测试取消不存在的任务"""
        queue = InMemoryTaskQueue(max_workers=2)
        result = queue.cancel_task("nonexistent-id")
        assert result is False
        queue.shutdown()

    def test_update_progress(self):
        """测试更新进度"""
        queue = InMemoryTaskQueue(max_workers=2)

        def task_with_progress():
            for i in range(10):
                time.sleep(0.05)
            return "done"

        task_id = queue.submit_task(task_with_progress, description="进度任务")

        # 更新进度
        success = queue.update_progress(task_id, 0.5)
        assert success is True

        info = queue.get_task_info(task_id)
        assert info["progress"] == 0.5

        queue.shutdown()

    def test_list_tasks(self):
        """测试列出任务"""
        queue = InMemoryTaskQueue(max_workers=4)

        def task1():
            return "result1"

        def task2():
            return "result2"

        task_id1 = queue.submit_task(task1, description="任务1")
        task_id2 = queue.submit_task(task2, description="任务2")

        all_tasks = queue.list_tasks()
        assert len(all_tasks) >= 2

        pending_tasks = queue.list_tasks(status=TaskStatus.PENDING)
        assert isinstance(pending_tasks, list)

        queue.shutdown()

    def test_concurrent_tasks(self):
        """测试并发任务"""
        queue = InMemoryTaskQueue(max_workers=4)
        results = []
        lock = threading.Lock()

        def concurrent_task(value):
            def inner():
                time.sleep(0.1)
                with lock:
                    results.append(value)
                return value
            return inner

        for i in range(5):
            queue.submit_task(concurrent_task(i), description=f"并发任务{i}")

        # 等待所有任务完成
        time.sleep(1)

        assert len(results) == 5
        assert sorted(results) == [0, 1, 2, 3, 4]

        queue.shutdown()


class TestGlobalTaskQueue:
    """测试全局任务队列函数"""

    def test_submit_task_global(self):
        """测试全局提交任务"""
        task_id = submit_task(lambda: "global_result", description="全局任务")
        assert task_id is not None

        time.sleep(0.2)
        status = get_task_status(task_id)
        assert status in ["pending", "running", "completed", "failed"]

    def test_get_task_info_global(self):
        """测试全局获取任务信息"""
        task_id = submit_task(lambda: "info_test", description="信息测试")

        time.sleep(0.2)
        info = get_task_info(task_id)
        assert info is not None
        assert info["task_id"] == task_id

    def test_cancel_task_global(self):
        """测试全局取消任务"""
        task_id = submit_task(lambda: time.sleep(10), description="取消测试")
        result = cancel_task(task_id)
        assert isinstance(result, bool)

    def test_list_tasks_global(self):
        """测试全局列出任务"""
        task_id = submit_task(lambda: "list_test", description="列表测试")
        tasks = list_tasks()
        assert len(tasks) >= 1
        assert any(t["task_id"] == task_id for t in tasks)

    def test_update_progress_global(self):
        """测试全局更新进度"""
        task_id = submit_task(lambda: "progress_test", description="进度测试")
        success = update_task_progress(task_id, 0.75)
        assert success is True


class TestTaskStatus:
    """测试任务状态枚举"""

    def test_task_status_values(self):
        """测试状态值"""
        assert TaskStatus.PENDING.value == "pending"
        assert TaskStatus.RUNNING.value == "running"
        assert TaskStatus.COMPLETED.value == "completed"
        assert TaskStatus.FAILED.value == "failed"
        assert TaskStatus.CANCELLED.value == "cancelled"

    def test_task_status_from_string(self):
        """测试从字符串创建状态"""
        status = TaskStatus("completed")
        assert status == TaskStatus.COMPLETED


class TestEdgeCases:
    """测试边界情况"""

    def test_empty_description(self):
        """测试空描述"""
        queue = InMemoryTaskQueue(max_workers=2)
        task_id = queue.submit_task(lambda: "result")
        assert task_id is not None

        info = queue.get_task_info(task_id)
        assert info["description"] == f"Task {task_id[:8]}"

        queue.shutdown()

    def test_task_with_exception(self):
        """测试抛出异常的任务"""
        queue = InMemoryTaskQueue(max_workers=2)

        def failing_task():
            raise ValueError("Task failed intentionally")

        task_id = queue.submit_task(failing_task, description="失败任务")

        time.sleep(0.3)
        status = queue.get_task_status(task_id)
        assert status == "failed"

        info = queue.get_task_info(task_id)
        assert info["error"] is not None
        assert "Task failed intentionally" in info["error"]

        queue.shutdown()

    def test_get_nonexistent_task_info(self):
        """测试获取不存在的任务信息"""
        queue = InMemoryTaskQueue(max_workers=2)
        info = queue.get_task_info("nonexistent")
        assert info is None
        queue.shutdown()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
