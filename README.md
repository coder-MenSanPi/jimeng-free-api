# Jimeng AI Free API

基于 Playwright 浏览器自动化的即梦 AI 免费接口服务，核心功能：**智能提示词泛化 + 批量抽卡**，专为大会员用户设计，文生图免费不收费。

## 核心亮点

- **智能提示词泛化**：输入一句简单描述，自动扩写生成多条专业提示词
- **批量抽卡**：大会员文生图免费，挂机任务批量生成素材
- **参考图支持**：支持多张参考图，精准控制角色一致性
- **视频生成**：支持 Seedance 2.0 视频生成

## 安装

```bash
pip install -r requirements.txt
playwright install chromium
```

## 环境配置

首次使用需要配置 `.env` 文件：

```bash
cp .env.example .env  # 或手动创建 .env 文件
```

编辑 `.env` 文件，填入你的 LLM API 信息（用于提示词泛化）：

```env
LLM_API_KEY="your-api-key"
LLM_API_BASE_URL="https://api.openai.com/v1"
LLM_MODEL="gpt-4o"
```

支持的 LLM 模型：OpenAI GPT 系列、DeepSeek、通义千问等兼容 OpenAI API 格式的大模型。

## 首次登录

```bash
python main.py login
```

浏览器会自动打开即梦 AI 页面，扫码登录即可。登录状态保存到 `auth_state/state.json`，后续无需重复登录。

## 快速使用

### CLI 命令行

```bash
# 文生图
python main.py image -p "一只橘猫坐在月亮上，卡通风格"

# 带参考图
python main.py image -p "2D风格" -r /path/to/ref.png

# 视频生成
python main.py video -p "一只猫在沙滩漫步" -d 10
```

### Web 服务

```bash
python server.py
```

访问 http://localhost:8000 使用可视化界面。

### HTTP API

```bash
# 文生图
curl -X POST http://localhost:8000/v1/images/generations \
  -H "Content-Type: application/json" \
  -d '{"prompt": "赛博朋克城市夜景", "n": 4}'

# 查询任务
curl http://localhost:8000/v1/tasks/{task_id}
```

## 主要参数

| 参数 | 说明 |
|------|------|
| `-p, --prompt` | 提示词 |
| `-n, --num` | 生成数量（默认 4） |
| `-r, --ref-image` | 参考图路径 |
| `-m, --model` | 模型（图片5.0 Lite / Seedance 2.0） |
| `-R, --resolution` | 分辨率（高清 2K / 超清 4K） |
| `-d, --duration` | 视频时长（5/10秒） |

## 注意事项

- `.env` 文件不要上传到 Git，已在 `.gitignore` 中排除
- `超清 4K` 需要付费会员，免费用户使用 `高清 2K`
- 文生图对大会员免费，视频生成可能收费
