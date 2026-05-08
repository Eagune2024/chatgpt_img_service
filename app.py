"""ChatGPT生图服务 - FastAPI主入口"""
import asyncio
import os
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
from queue_manager import QueueManager, TaskStatus, ImageTask
from image_generator import ImageGenerator

# 全局对象
queue_manager = QueueManager(max_size=config.MAX_QUEUE_SIZE)
image_gen = ImageGenerator()
worker_running = False


# --- 请求模型 ---
class GenerateRequest(BaseModel):
    prompt: str


# --- 后台Worker ---
async def worker_loop():
    """从队列中取任务并执行生图"""
    global worker_running
    worker_running = True
    print("[Worker] 后台Worker已启动")

    while worker_running:
        task_id = await queue_manager.get_task_id()
        try:
            task = queue_manager.get_task(task_id)
            if not task:
                queue_manager.task_done(task_id)
                continue

            queue_manager.update_status(task_id, TaskStatus.PROCESSING, progress="正在操作浏览器生图...")
            print(f"[Worker] 开始处理任务: {task_id} | prompt: {task.prompt[:50]}...")

            # 执行生图
            result_path = await asyncio.to_thread(
                image_gen.generate_image, task.prompt, task_id
            )

            if result_path and os.path.exists(result_path):
                queue_manager.update_status(
                    task_id, TaskStatus.COMPLETED,
                    progress="生成完成",
                    result_path=result_path
                )
                print(f"[Worker] 任务完成: {task_id} -> {result_path}")
            else:
                queue_manager.update_status(
                    task_id, TaskStatus.FAILED,
                    progress="生图失败",
                    error="图片生成失败或超时"
                )
                print(f"[Worker] 任务失败: {task_id}")

        except Exception as e:
            queue_manager.update_status(
                task_id, TaskStatus.FAILED,
                progress="异常",
                error=str(e)
            )
            print(f"[Worker] 任务异常: {task_id} | {e}")
        finally:
            queue_manager.task_done(task_id)


# --- FastAPI生命周期 ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动
    image_gen.init_driver()
    asyncio.create_task(worker_loop())
    yield
    # 关闭
    global worker_running
    worker_running = False


app = FastAPI(title="ChatGPT Image Generation Service", lifespan=lifespan)


# --- API路由 ---
@app.post("/generate")
async def generate(req: GenerateRequest):
    """提交生图请求"""
    if not req.prompt or not req.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt不能为空")

    if queue_manager.queue.full():
        raise HTTPException(status_code=503, detail="队列已满，请稍后重试")

    task_id = queue_manager.add_task(req.prompt.strip())
    await queue_manager.put_task(task_id)

    return {
        "task_id": task_id,
        "status": "pending",
        "message": "任务已加入队列"
    }


@app.get("/status/{task_id}")
async def get_status(task_id: str):
    """查询任务状态"""
    task = queue_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    return {
        "task_id": task.task_id,
        "status": task.status.value,
        "progress": task.progress,
        "prompt": task.prompt,
        "created_at": task.created_at,
        "error": task.error
    }


@app.get("/result/{task_id}")
async def get_result(task_id: str):
    """获取结果图片"""
    task = queue_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    if task.status != TaskStatus.COMPLETED:
        raise HTTPException(
            status_code=400,
            detail=f"任务尚未完成，当前状态: {task.status.value}"
        )

    if not task.result_path or not os.path.exists(task.result_path):
        raise HTTPException(status_code=404, detail="结果文件不存在")

    return FileResponse(
        task.result_path,
        media_type="image/png",
        filename=os.path.basename(task.result_path)
    )


@app.get("/result/{task_id}/path")
async def get_result_path(task_id: str):
    """获取结果图片路径(不返回文件)"""
    task = queue_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    if task.status != TaskStatus.COMPLETED:
        raise HTTPException(
            status_code=400,
            detail=f"任务尚未完成，当前状态: {task.status.value}"
        )

    return {
        "task_id": task_id,
        "result_path": task.result_path,
        "url": f"http://localhost:{config.SERVICE_PORT}/result/{task_id}"
    }


@app.get("/queue")
async def get_queue_status():
    """查看队列状态"""
    stats = queue_manager.get_queue_stats()
    return {
        "queue": stats,
        "max_size": config.MAX_QUEUE_SIZE
    }


@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "ok",
        "worker_running": worker_running,
        "driver_connected": image_gen.driver is not None
    }


# 挂载静态文件目录
app.mount("/output", StaticFiles(directory=config.OUTPUT_DIR), name="output")


if __name__ == "__main__":
    import uvicorn
    print(f"启动服务: http://localhost:{config.SERVICE_PORT}")
    print(f"API文档: http://localhost:{config.SERVICE_PORT}/docs")
    uvicorn.run(app, host=config.SERVICE_HOST, port=config.SERVICE_PORT)
