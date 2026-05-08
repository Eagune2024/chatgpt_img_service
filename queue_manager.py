"""请求队列管理"""
import asyncio
import uuid
import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, Optional
from threading import Lock


class TaskStatus(Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ImageTask:
    task_id: str
    prompt: str
    status: TaskStatus = TaskStatus.PENDING
    result_path: Optional[str] = None
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    progress: str = "等待中"


class QueueManager:
    def __init__(self, max_size: int = 10):
        self.queue = asyncio.Queue(maxsize=max_size)
        self.tasks: Dict[str, ImageTask] = {}
        self.lock = Lock()

    def add_task(self, prompt: str) -> str:
        task_id = str(uuid.uuid4())[:8]
        task = ImageTask(task_id=task_id, prompt=prompt)
        with self.lock:
            self.tasks[task_id] = task
        return task_id

    async def put_task(self, task_id: str):
        await self.queue.put(task_id)

    async def get_task_id(self) -> str:
        return await self.queue.get()

    def task_done(self, task_id: str):
        self.queue.task_done()

    def update_status(self, task_id: str, status: TaskStatus, progress: str = "", result_path: str = None, error: str = None):
        with self.lock:
            if task_id in self.tasks:
                task = self.tasks[task_id]
                task.status = status
                task.progress = progress
                if result_path:
                    task.result_path = result_path
                if error:
                    task.error = error
                if status == TaskStatus.PROCESSING:
                    task.started_at = time.time()
                elif status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
                    task.completed_at = time.time()

    def get_task(self, task_id: str) -> Optional[ImageTask]:
        with self.lock:
            return self.tasks.get(task_id)

    def get_queue_stats(self) -> dict:
        with self.lock:
            stats = {"pending": 0, "processing": 0, "completed": 0, "failed": 0}
            for task in self.tasks.values():
                stats[task.status.value] += 1
            stats["queue_size"] = self.queue.qsize()
            return stats
