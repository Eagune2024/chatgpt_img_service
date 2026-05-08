"""ChatGPT生图服务配置"""
import os

# 服务配置
SERVICE_HOST = "0.0.0.0"
SERVICE_PORT = 18767

# ChatGPT配置
CHATGPT_URL = "https://chatgpt.com/images"
IMAGE_GEN_TIMEOUT = 120  # 生图超时(秒)
MAX_RETRIES = 2

# 队列配置
MAX_QUEUE_SIZE = 10
WORKER_COUNT = 1  # 同时生图worker数(浏览器单线程操作建议为1)

# 输出配置
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)
