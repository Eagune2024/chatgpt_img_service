#!/bin/bash
# ChatGPT生图服务 - 测试脚本
# 用法: ./test.sh "你的提示词"

BASE_URL="http://localhost:18767"
PROMPT="${1:-一只可爱的猫咪在月光下散步，水彩画风格}"

echo "=== ChatGPT生图服务测试 ==="
echo "提示词: $PROMPT"
echo ""

# 1. 健康检查
echo "[1/5] 健康检查..."
HEALTH=$(curl -s $BASE_URL/health)
echo "  $HEALTH"
echo ""

# 2. 提交生图请求
echo "[2/5] 提交生图请求..."
RESPONSE=$(curl -s -X POST $BASE_URL/generate \
  -H "Content-Type: application/json" \
  -d "{\"prompt\": \"$PROMPT\"}")
echo "  $RESPONSE"
TASK_ID=$(echo $RESPONSE | grep -o '"task_id":"[^"]*"' | cut -d'"' -f4)

if [ -z "$TASK_ID" ]; then
  echo "  ❌ 获取task_id失败"
  exit 1
fi
echo "  ✅ Task ID: $TASK_ID"
echo ""

# 3. 轮询状态
echo "[3/5] 等待生图完成..."
STATUS="pending"
RETRIES=0
MAX_RETRIES=60
while [ "$STATUS" != "completed" ] && [ "$STATUS" != "failed" ] && [ $RETRIES -lt $MAX_RETRIES ]; do
  sleep 5
  STATUS_RESP=$(curl -s $BASE_URL/status/$TASK_ID)
  STATUS=$(echo $STATUS_RESP | grep -o '"status":"[^"]*"' | cut -d'"' -f4)
  PROGRESS=$(echo $STATUS_RESP | grep -o '"progress":"[^"]*"' | cut -d'"' -f4)
  echo "  [${RETRIES}s] 状态: $STATUS - $PROGRESS"
  RETRIES=$((RETRIES+5))
done
echo ""

# 4. 查看队列
echo "[4/5] 队列状态..."
QUEUE=$(curl -s $BASE_URL/queue)
echo "  $QUEUE"
echo ""

# 5. 下载图片
if [ "$STATUS" = "completed" ]; then
  echo "[5/5] 下载图片..."
  curl -o "./output/${TASK_ID}.png" $BASE_URL/result/$TASK_ID
  echo "  ✅ 图片已保存: ./output/${TASK_ID}.png"
else
  echo "[5/5] ❌ 生图失败: $STATUS"
fi

echo ""
echo "=== 测试完成 ==="
