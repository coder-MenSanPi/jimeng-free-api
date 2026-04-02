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
API Key 创建 / 管理地址：
https://console.ucloud.cn/modelverse/experience/api-key
模型控制台入口：
https://console.ucloud.cn/modelverse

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

## 批量生成（剧本/人物素材）

支持传入 JSON 格式的剧本数据，批量生成人物和场景素材：

```bash
python batch_generate.py --data.json
```

### 数据格式

```json
{
  "人物": [
    {
      "姓名": "林霄",
      "描述": "现代都市青年，体态匀称，气质内敛且带着一丝孤独感。现实中被生活裹挟且患有恐高症，但在梦境中展现出对自由的极度渴望与执着，眼神在恐惧与隐秘的欣喜间切换，具有引发共鸣的破碎感与坚韧感。\n\n用途：第一视角男主角，剧情的核心驱动者。通过他深夜灵魂抽离、高空飞行对抗恐惧，并在注视中获得治愈的经历，展现全剧"恐惧与治愈"的主题。",
      "类型": "maleLead"
    },
    {
      "姓名": "苏清",
      "描述": "都市女孩，面容清丽脱俗，气质恬静温婉。常戴着白色头戴式耳机，神态专注而平和，在暖黄色的灯光下散发着令人安心、温暖的柔和美感。\n\n用途：男主角在失控高空中的"视觉锚点"与心灵解药。她在深夜专注学习的静谧状态，抚平了男主的恐高战栗，是全剧治愈力量的来源，并在结尾构成悬念反转。",
      "类型": "femaleLead"
    }
  ],
  "场景": [
    {
      "名称": "林霄的卧室",
      "描述": "午夜时分极度安静的私人空间。初入梦时笼罩在幽暗、冷峻的蓝灰调中，月光如冰冷的霜雪铺在木地板上；梦醒时分转为静谧的微暖调，空气中漂浮着安静的尘埃，具有强烈的现实沉淀感。\n\n用途：现实与梦境的交界点，是男主灵魂抽离（入梦）与阶梯式下坠回归肉体（苏醒）的起始与终点场所。"
    },
    {
      "名称": "500米极限高空",
      "描述": "极度压抑、幽暗冰冷的夜空顶点。上方是看不见却坚硬的无形穹顶，碰撞会泛起冰蓝色能量涟漪；下方是深渊般的钢铁森林，马路车流被拉扯成疯狂旋转的刺眼红白光轨漩涡，四周伴有实质般的冷风白雾。\n\n用途：男主飞行的物理极限与心理恐惧的最高点，用于极致放大男主的恐高症与失控感，营造强烈的视觉冲击与压迫氛围。"
    }
  ]
}
```

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| `姓名` | string | 人物名称 |
| `描述` | string | 人物详细描述（支持换行符 `\n`），会用于提示词扩写 |
| `类型` | string | 人物类型，如 `maleLead`、`femaleLead`、`maleSupport`、`femaleSupport` 等 |
| `名称` | string | 场景名称 |
| `描述` | string | 场景详细描述，会用于提示词扩写 |

## 注意事项

- `.env` 文件不要上传到 Git，已在 `.gitignore` 中排除
- `超清 4K` 需要付费会员，免费用户使用 `高清 2K`
- 文生图对大会员免费，视频生成可能收费
