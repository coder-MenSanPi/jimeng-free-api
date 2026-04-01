# Jimeng AI Free API

基于 Python + Playwright 浏览器自动化的即梦 AI 接口服务，支持文生图（含参考图）和 Seedance 2.0 视频生成。

## 安装

```bash
pip install -r requirements.txt
playwright install chromium
```

## 首次登录

使用前必须先扫码登录，登录状态会保存到 `auth_state/state.json`：

```bash
python main.py login
```

浏览器会自动打开即梦 AI 页面，手动扫码登录即可。登录成功后状态自动保存，后续无需重复登录。

---

## 方式一：CLI 命令行

### 文生图

```bash
# 基础用法
python main.py image -p "一只橘猫坐在月亮上，卡通风格"

# 指定模型和分辨率
python main.py image -p "赛博朋克城市" -m "图片5.0 Lite" -R "高清 2K"

# 带参考图（可多张）
python main.py image -p "2D风格" -r /path/to/ref1.png -r /path/to/ref2.jpg

# 指定下载数量
python main.py image -p "风景画" -n 2
```

**参数说明：**

| 参数 | 缩写 | 默认值 | 说明 |
|------|------|--------|------|
| `--prompt` | `-p` | 必填 | 图片描述提示词 |
| `--num` | `-n` | 4 | 下载图片数量 |
| `--model` | `-m` | 图片5.0 Lite | 模型名称 |
| `--resolution` | `-R` | 超清 4K | 分辨率（超清 4K 需会员） |
| `--ref-image` | `-r` | 无 | 参考图路径，可多次指定 |
| `--headless` | - | False | 无头模式运行 |

**可选模型：** `图片5.0 Lite`、`图片4.6`、`图片 4.5`、`图片 4.1`、`图片 4.0`、`图片 3.1`、`图片 3.0`

**可选分辨率：** `高清 2K`、`超清 4K`（超清 4K 需要付费会员）

### 视频生成（Seedance 2.0 全能参考）

所有视频生成均走 **视频生成模式 + Seedance 2.0 + 全能参考**，无论是否有参考图。

```bash
# 纯文生视频
python main.py video -p "一只猫在沙滩上漫步，电影感"

# 指定比例和时长
python main.py video -p "日落场景，一个女孩在沙滩跳舞" -r 16:9 -d 10

# 带参考图（普通模式，不需要在 prompt 里 @ 引用）
python main.py video -p "让画面动起来" -i /path/to/ref.png

# 带参考图 + prompt 里 @ 引用（图生视频精准控制角色）
# 格式：-i "别名:图片路径"，prompt 里用 @别名 引用对应角色
python main.py video \
  -p "女孩@girl哭的很伤心，男孩@boy在看着女孩@girl笑哈哈" \
  -r 16:9 -d 10 \
  -m "Seedance 2.0" \
  -i "girl:/参考图/女主参考图1.png" \
  -i "boy:/参考图/男主参考图1.png"
```

**参数说明：**

| 参数 | 缩写 | 默认值 | 说明 |
|------|------|--------|------|
| `--prompt` | `-p` | 必填 | 视频描述提示词，支持 `@别名` 引用参考图 |
| `--image` | `-i` | 无 | 参考文件路径，支持两种格式（见下表） |
| `--model` | `-m` | Seedance 2.0 | 模型名称 |
| `--ratio` | `-r` | 16:9 | 宽高比（16:9 / 9:16 / 1:1） |
| `--duration` | `-d` | 5 | 视频时长（秒，5 或 10） |
| `--headless` | - | False | 无头模式运行 |

**`-i` 参数两种格式：**

| 格式 | 示例 | 说明 |
|------|------|------|
| 普通路径 | `-i /path/to/img.png` | 上传参考图，文件名（不含扩展名）作为别名 |
| 带别名 | `-i "girl:/path/to/img.png"` | 上传参考图，在 prompt 里用 `@girl` 精准引用 |

**可选模型：** `Seedance 2.0`、`Seedance 2.0 Fast`、`Seedance 1.5 Pro`、`Seedance 1.0`、`Seedance 1.0 Fast`、`Seedance 1.0 mini`

---

## 方式二：HTTP API 服务

### 启动服务

```bash
python server.py
# 默认监听 0.0.0.0:8000
```

### 接口列表

#### 1. 健康检查

```
GET /health
```

```bash
curl http://localhost:8000/health
```

响应：
```json
{
  "status": "ok",
  "logged_in": true,
  "pending_tasks": 0
}
```

#### 2. 文生图

```
POST /v1/images/generations
```

**请求体：**

```json
{
  "prompt": "一只橘猫坐在月亮上",
  "n": 4,
  "model": "图片5.0 Lite",
  "resolution": "高清 2K",
  "image_paths": null
}
```

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `prompt` | string | 是 | - | 图片描述提示词 |
| `n` | int | 否 | 4 | 下载图片数量 |
| `model` | string | 否 | 图片5.0 Lite | 模型名称 |
| `resolution` | string | 否 | 超清 4K | 分辨率 |
| `image_paths` | list[string] | 否 | null | 参考图本地路径列表 |

**示例：**

```bash
# 纯文生图
curl -X POST http://localhost:8000/v1/images/generations \
  -H "Content-Type: application/json" \
  -d '{"prompt": "赛博朋克城市夜景", "resolution": "高清 2K"}'

# 带参考图
curl -X POST http://localhost:8000/v1/images/generations \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "2D风格",
    "resolution": "高清 2K",
    "image_paths": ["/absolute/path/to/ref.png"]
  }'
```

响应：
```json
{
  "task_id": "043c28dd-ccfd-4b69-9579-e2f3f490e79a",
  "status": "queued",
  "message": "Image generation task created."
}
```

#### 3. 视频生成

```
POST /v1/videos/generations
```

**请求体：**

```json
{
  "prompt": "一只猫在沙滩漫步",
  "duration": 10,
  "ratio": "16:9",
  "model": "Seedance 2.0",
  "image_urls": null
}
```

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `prompt` | string | 是 | - | 视频描述提示词，支持 `@别名` 引用参考图 |
| `duration` | int | 否 | 10 | 视频时长（秒，5 或 10） |
| `ratio` | string | 否 | 16:9 | 宽高比（16:9 / 9:16 / 1:1） |
| `model` | string | 否 | Seedance 2.0 | 模型名称 |
| `image_urls` | array[string] | 否 | null | 参考图路径列表，支持两种格式：普通路径或带别名格式（如 "girl:/path/to/img.png"） |

**示例：**

```bash
# 纯文生视频
curl -X POST http://localhost:8000/v1/videos/generations \
  -H "Content-Type: application/json" \
  -d '{"prompt": "日落海滩，电影感", "ratio": "16:9"}'

# 带参考图（普通模式）
curl -X POST http://localhost:8000/v1/videos/generations \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "让画面动起来",
    "ratio": "16:9",
    "image_urls": ["/path/to/ref.png"]
  }'

# 带参考图 + prompt 里 @ 引用（图生视频精准控制角色）
curl -X POST http://localhost:8000/v1/videos/generations \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "女孩@girl哭的很伤心，男孩@boy在看着女孩@girl笑哈哈",
    "ratio": "16:9",
    "duration": 10,
    "model": "Seedance 2.0",
    "image_urls": ["girl:/参考图/女主参考图1.png", "boy:/参考图/男主参考图1.png"]
  }'
```

**响应：**
```json
{
  "task_id": "12345678-1234-1234-1234-1234567890ab",
  "status": "queued",
  "message": "Video generation task created."
}
```

#### 4. 查询任务状态

```
GET /v1/tasks/{task_id}
```

```bash
curl http://localhost:8000/v1/tasks/043c28dd-ccfd-4b69-9579-e2f3f490e79a
```

响应（处理中）：
```json
{
  "task_id": "043c28dd-ccfd-4b69-9579-e2f3f490e79a",
  "status": "processing",
  "created_at": "2026-03-13T10:13:31.132309",
  "result": null,
  "error": null
}
```

响应（完成）：
```json
{
  "task_id": "043c28dd-ccfd-4b69-9579-e2f3f490e79a",
  "status": "completed",
  "created_at": "2026-03-13T10:13:31.132309",
  "result": [
    "/path/to/output/jimeng_img_1_20260313_101517.webp",
    "/path/to/output/jimeng_img_2_20260313_101517.webp"
  ],
  "error": null
}
```

**任务状态：** `queued` → `processing` → `completed` / `failed`

#### 5. 下载生成文件

```
GET /v1/files/{filename}
```

```bash
curl -O http://localhost:8000/v1/files/jimeng_img_1_20260313_101517.webp
```

---

## 完整调用流程示例

```bash
# 1. 登录（首次）
python main.py login

# 2. 启动 API 服务
python server.py &

# 3. 提交生成任务
TASK_ID=$(curl -s -X POST http://localhost:8000/v1/images/generations \
  -H "Content-Type: application/json" \
  -d '{"prompt": "一只橘猫", "resolution": "高清 2K"}' | python -c "import sys,json; print(json.load(sys.stdin)['task_id'])")

echo "Task ID: $TASK_ID"

# 4. 轮询任务状态（每 10 秒查一次）
while true; do
  STATUS=$(curl -s http://localhost:8000/v1/tasks/$TASK_ID)
  echo $STATUS | python -m json.tool
  echo $STATUS | python -c "import sys,json; s=json.load(sys.stdin)['status']; exit(0 if s in ('completed','failed') else 1)" && break
  sleep 10
done
```

## 输出目录

生成的图片/视频保存在项目根目录的 `output/` 文件夹下。

## 注意事项

- 首次使用必须先执行 `python main.py login` 扫码登录
- `超清 4K` 分辨率需要付费会员，免费用户请使用 `高清 2K`
- 浏览器自动化有一定耗时，图片生成约 30-60 秒，视频生成约 2-5 分钟
- API 服务同一时间只能处理一个任务（单浏览器实例）
- `image_paths` 和 `image_urls` 参数需要传服务器本地的绝对路径

## 错误码说明

| 状态码 | 描述 | 可能原因 |
|--------|------|----------|
| 400 | Bad Request | 请求参数错误或格式不正确 |
| 401 | Unauthorized | 未登录或登录状态过期 |
| 404 | Not Found | 请求的资源不存在 |
| 500 | Internal Server Error | 服务器内部错误 |
| 503 | Service Unavailable | 服务繁忙或正在处理其他任务 |

## 最佳实践

1. **任务轮询**：对于长时间运行的任务（如视频生成），建议使用指数退避策略进行轮询，避免频繁请求导致服务压力过大。

2. **错误处理**：实现完善的错误处理机制，特别是对 401 错误（登录状态过期），需要重新执行登录流程。

3. **参数验证**：在调用 API 前，确保所有必填参数都已提供，并且参数值符合要求（如视频时长只能是 5 或 10 秒）。

4. **参考图使用**：使用参考图时，确保提供的是服务器本地的绝对路径，并且文件格式正确。

5. **并发控制**：由于 API 服务同一时间只能处理一个任务，避免同时提交多个生成任务，应等待前一个任务完成后再提交新任务。
