# ChatGPT生图服务

通过FastAPI + TMWebDriver搭建的ChatGPT图片生成队列服务。
用户浏览器保留登录态，通过WebSocket扩展接管浏览器自动化生图。

## 功能
- **HTTP API**: POST提交生图请求，返回task_id
- **异步队列**: 任务排队，后台单Worker消费
- **浏览器自动化**: TMWebDriver操作用户已登录的ChatGPT
- **状态查询**: 实时查询任务进度
- **结果下载**: 完成后可获取图片文件或路径

## 启动

```bash
# 1. 确保Chrome已打开并登录chatgpt.com，且TMWebDriver扩展已安装
# 2. 安装依赖
pip install -r requirements.txt

# 3. 启动服务
python app.py
```

服务默认运行在 `http://localhost:18767`

## API接口

### POST /generate
提交生图请求
```json
{"prompt": "一只可爱的猫咪在草地上"}
```
返回: `{"task_id": "xxx", "status": "pending", "message": "任务已加入队列"}`

### GET /status/{task_id}
查询任务状态
返回: `{"task_id": "xxx", "status": "processing|completed|failed", "progress": "...", "prompt": "...", "error": null}`

### GET /result/{task_id}
获取结果图片文件（PNG）

### GET /result/{task_id}/path
获取结果图片路径信息

### GET /queue
查看队列统计
返回: `{"queue": {"pending": 1, "processing": 1, "completed": 5, "failed": 0, "queue_size": 1}, "max_size": 10}`

### GET /health
健康检查
返回: `{"status": "ok", "worker_running": true, "driver_connected": true}`

### GET /docs
FastAPI交互式API文档

## 架构

```
app.py (FastAPI)
├── POST /generate → QueueManager.add_task() → async Queue
├── background worker → QueueManager.get_task_id() → ImageGenerator.generate_image()
│   └── TMWebDriver → 浏览器操作ChatGPT → 下载图片
├── GET /status → QueueManager.get_task()
└── GET /result → FileResponse
```

## 前置要求
1. Chrome浏览器已安装TMWebDriver扩展
2. 已登录chatgpt.com
3. Python 3.11+

## 输出
生成的图片保存在 `./output/` 目录
