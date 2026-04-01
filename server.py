from __future__ import annotations

import os
import re
import uuid
import asyncio
import json
import httpx
from typing import Optional, List
from datetime import datetime

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from auth import JimengAuth, has_saved_state
from text_to_image import generate_image
from text_to_video import generate_video
from config import OUTPUT_DIR, DEFAULT_IMAGE_MODEL, DEFAULT_IMAGE_RESOLUTION

app = FastAPI(title="Jimeng AI API", description="Jimeng AI text-to-image & Seedance 2.0 video generation API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = os.path.join(OUTPUT_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

_auth: Optional[JimengAuth] = None
_tasks: dict[str, dict] = {}
_task_queue: asyncio.Queue = None


class ImageRequest(BaseModel):
    prompt: str
    n: int = 4
    model: str = DEFAULT_IMAGE_MODEL
    resolution: str = DEFAULT_IMAGE_RESOLUTION
    image_paths: Optional[List[str]] = None


class VideoRequest(BaseModel):
    prompt: str
    duration: int = 5
    ratio: str = "16:9"
    model: str = "Seedance 2.0"
    image_paths: Optional[List[str]] = None  # 可选：手动指定，否则自动从角色库匹配


class TaskResponse(BaseModel):
    task_id: str
    status: str
    message: str


class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    created_at: str
    result: Optional[list[str]] = None
    error: Optional[str] = None


async def _get_auth() -> JimengAuth:
    global _auth
    if _auth is None:
        headless = os.environ.get("HEADLESS", "false").lower() == "true"
        _auth = JimengAuth(headless=headless)
        await _auth.start()
        if _auth.page is None:
            raise RuntimeError("浏览器初始化失败，page 为 None")
        if not await _auth.ensure_logged_in():
            raise RuntimeError("未登录。请先运行 python main.py login 扫码登录")
    return _auth


async def _queue_worker():
    """Single worker that processes tasks one by one."""
    while True:
        task_id, task_type, kwargs = await _task_queue.get()
        try:
            _tasks[task_id]["status"] = "processing"
            auth = await _get_auth()

            if task_type == "image":
                # 只提交到即梦，不等待结果、不下载图片
                await generate_image(
                    auth.page, kwargs["prompt"], kwargs["n"],
                    kwargs["model"], kwargs["resolution"], kwargs.get("image_paths"),
                )
                _tasks[task_id]["status"] = "submitted"
                _tasks[task_id]["result"] = []
            elif task_type == "video":
                paths = await generate_video(
                    auth.page, kwargs["prompt"], kwargs.get("image_paths") or None,
                    kwargs["model"], kwargs["ratio"], kwargs["duration"],
                )
                _tasks[task_id]["status"] = "completed"
                _tasks[task_id]["result"] = paths
            else:
                raise ValueError(f"Unknown task type: {task_type}")
        except Exception as e:
            _tasks[task_id]["status"] = "failed"
            _tasks[task_id]["error"] = str(e)
        finally:
            _task_queue.task_done()


@app.on_event("startup")
async def startup():
    global _task_queue
    _task_queue = asyncio.Queue()
    asyncio.create_task(_queue_worker())


@app.get("/health")
async def health():
    queue_size = _task_queue.qsize() if _task_queue else 0
    return {
        "status": "ok",
        "logged_in": has_saved_state(),
        "pending_tasks": sum(1 for t in _tasks.values() if t["status"] == "processing"),
        "queued_tasks": queue_size,
    }


@app.post("/v1/images/generations", response_model=TaskResponse)
async def create_image(req: ImageRequest):
    task_id = str(uuid.uuid4())
    _tasks[task_id] = {
        "status": "queued",
        "created_at": datetime.now().isoformat(),
        "result": None,
        "error": None,
    }
    await _task_queue.put((task_id, "image", {
        "prompt": req.prompt, "n": req.n, "model": req.model,
        "resolution": req.resolution, "image_paths": req.image_paths,
    }))
    return TaskResponse(task_id=task_id, status="queued", message="Image generation task queued.")


@app.post("/v1/videos/generations", response_model=TaskResponse)
async def create_video(req: VideoRequest):
    task_id = str(uuid.uuid4())
    _tasks[task_id] = {
        "status": "queued",
        "created_at": datetime.now().isoformat(),
        "result": None,
        "error": None,
    }
    await _task_queue.put((task_id, "video", {
        "prompt": req.prompt, "ratio": req.ratio,
        "duration": req.duration, "model": req.model,
        "image_paths": req.image_paths,
    }))
    return TaskResponse(task_id=task_id, status="queued", message="Video generation task queued.")


@app.get("/v1/tasks/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str):
    if task_id not in _tasks:
        raise HTTPException(status_code=404, detail="Task not found.")
    task = _tasks[task_id]
    return TaskStatusResponse(
        task_id=task_id,
        status=task["status"],
        created_at=task["created_at"],
        result=task.get("result"),
        error=task.get("error"),
    )


@app.get("/v1/files/{filename}")
async def get_file(filename: str):
    filepath = os.path.join(OUTPUT_DIR, filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(filepath)


class PromptExpandRequest(BaseModel):
    description: str = ""
    image_type: str = ""
    composition: str = ""
    lighting: str = ""
    style: str = ""
    count: int = 4


class PromptExpandResponse(BaseModel):
    prompts: List[str]
    grouped: Optional[List[dict]] = None


class AssetItem(BaseModel):
    id: int
    name: str
    desc: str
    type: str
    composition: str = ""
    lighting: str = ""
    style: str = ""
    selected: bool = True


class BatchExpandRequest(BaseModel):
    assets: List[AssetItem]
    count: int = 1  # 每个资产生成的提示词数量


PROMPTS_DIR = os.path.join(os.path.dirname(__file__), "prompts")

# 场景关键词：描述中包含这些词时自动归类为场景
_SCENE_KEYWORDS = [
    "空间", "建筑", "房间", "宫殿", "大厅", "走廊", "地下室", "废墟", "城市",
    "街道", "场景", "环境", "室内", "室外", "遗址", "工厂", "据点", "塔",
    "穹顶", "深渊", "暗河", "基地", "站点", "门口", "入口", "出口",
    "灯光", "霓虹", "废土", "垃圾", "金属堆", "铁丝网", "站台",
]
# 人物关键词：描述中包含这些词时自动归类为人物
_PERSON_KEYWORDS = [
    "外貌", "五官", "身材", "体态", "发型", "短发", "长发", "眼神",
    "气质", "性格", "穿着", "服装", "制服", "西装", "战术", "义肢",
    "义眼", "义腿", "疤痕", "领袖", "战士", "战士", "指挥官", "首领",
]


def _auto_classify(name: str, desc: str, declared_type: str) -> str:
    """根据关键词自动分类资产类型，fallback 用于未指定类型的情况"""
    if declared_type in ("人物", "场景"):
        return declared_type
    text = (name + desc).lower()
    scene_score = sum(1 for kw in _SCENE_KEYWORDS if kw in text)
    person_score = sum(1 for kw in _PERSON_KEYWORDS if kw in text)
    return "场景" if scene_score > person_score else "人物"


def _load_prompt_md(name: str):
    filepath = os.path.join(PROMPTS_DIR, f"{name}.md")
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    sys_match = re.search(r"## System Prompt[^\n]*\n([\s\S]*?)(?=\n## User Prompt Template[^\n]*|$)", content)
    usr_match = re.search(r"## User Prompt Template[^\n]*\n([\s\S]*?)$", content)
    system_prompt = sys_match.group(1).strip() if sys_match else ""
    user_template = usr_match.group(1).strip() if usr_match else ""
    print(f"[LOAD-PROMPT] 模板={name}, system_prompt长度={len(system_prompt)}, user_template长度={len(user_template)}")
    if not system_prompt:
        print(f"[LOAD-PROMPT] ⚠️ 模板 {name} 的 System Prompt 解析为空，请检查 md 文件标题格式")
    if not user_template:
        print(f"[LOAD-PROMPT] ⚠️ 模板 {name} 的 User Prompt Template 解析为空，请检查 md 文件标题格式")
    return system_prompt, user_template


@app.post("/v1/prompts/expand", response_model=PromptExpandResponse)
async def expand_prompts(req: PromptExpandRequest):
    if not req.description.strip() and not req.image_type and not req.composition and not req.lighting and not req.style:
        raise HTTPException(status_code=400, detail="请至少选择图片类型或填写描述")

    llm_api_key = os.environ.get("LLM_API_KEY")
    llm_base_url = os.environ.get("LLM_API_BASE_URL")
    llm_model = os.environ.get("LLM_MODEL")

    if not llm_api_key or not llm_base_url or not llm_model:
        raise HTTPException(status_code=500, detail="LLM API 未配置。请设置 LLM_API_KEY, LLM_API_BASE_URL, LLM_MODEL 环境变量")

    if req.image_type == "场景图":
        system_prompt, user_template = _load_prompt_md("expand_prompt_scence")
    else:
        system_prompt, user_template = _load_prompt_md("expand_prompt_person")

    user_prompt = user_template \
        .replace("{description}", req.description or "无") \
        .replace("{image_type}", req.image_type or "无") \
        .replace("{composition}", req.composition or "无") \
        .replace("{lighting}", req.lighting or "无") \
        .replace("{style}", req.style or "无") \
        .replace("{count}", str(req.count))

    full_prompt = f"[System Instructions]\n{system_prompt}\n\n[User Request]\n{user_prompt}"
    print(f"[EXPAND] ══════════════════════════════════════")
    print(f"[EXPAND] image_type={req.image_type}, template={'场景' if req.image_type == '场景图' else '人物'}")
    print(f"[EXPAND] system_prompt长度={len(system_prompt)}, user_prompt长度={len(user_prompt)}")
    print(f"[EXPAND] ─── 完整发送给LLM的内容 ───")
    print(full_prompt)
    print(f"[EXPAND] ─── 内容结束 ───")

    try:
        async with httpx.AsyncClient(timeout=480) as client:
            resp = await client.post(
                f"{llm_base_url}/chat/completions",
                headers={"Authorization": f"Bearer {llm_api_key}", "Content-Type": "application/json"},
                json={
                    "model": llm_model,
                    "messages": [
                        {"role": "user", "content": f"[System Instructions]\n{system_prompt}\n\n[User Request]\n{user_prompt}"},
                    ],
                },
            )
    except httpx.ConnectError as e:
        print(f"[ERROR] LLM API 连接失败: {e}")
        raise HTTPException(status_code=502, detail=f"LLM API 连接失败: {e}")
    except httpx.TimeoutException as e:
        print(f"[ERROR] LLM API 请求超时: {e}")
        raise HTTPException(status_code=504, detail=f"LLM API 请求超时: {e}")

    if resp.status_code != 200:
        print(f"[ERROR] LLM API 调用失败 status={resp.status_code} body={resp.text[:500]}")
        raise HTTPException(status_code=502, detail=f"LLM API 调用失败: {resp.text}")

    content = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
    print(f"[EXPAND] LLM 返回 (len={len(content)}): {content[:500]}")

    # 去除 markdown 代码块包裹
    stripped = re.sub(r"```(?:json)?\s*", "", content)
    stripped = re.sub(r"\s*```", "", stripped)

    json_match = re.search(r"\[[\s\S]*\]", stripped)
    if not json_match:
        raise HTTPException(status_code=502, detail=f"LLM 返回格式异常，无法解析提示词。LLM 原始返回: {content[:300]}")

    try:
        prompts = json.loads(json_match.group(0))
    except json.JSONDecodeError:
        raw = json_match.group(0)
        fixed = ""
        in_str = False
        i = 0
        while i < len(raw):
            ch = raw[i]
            if ch == "\\" and in_str:
                fixed += ch + (raw[i + 1] if i + 1 < len(raw) else "")
                i += 2
                continue
            if ch == '"':
                in_str = not in_str
            if in_str and ch in ("\n", "\r"):
                fixed += "\\n"
                i += 1
                continue
            fixed += ch
            i += 1
        prompts = json.loads(fixed)

    if not isinstance(prompts, list):
        raise HTTPException(status_code=502, detail="LLM 返回格式异常")

    return PromptExpandResponse(prompts=[str(p) for p in prompts])


@app.post("/v1/prompts/batch-expand", response_model=PromptExpandResponse)
async def batch_expand_prompts(req: BatchExpandRequest):
    """批量处理导入的视觉资产，为每个资产生成提示词"""
    llm_api_key = os.environ.get("LLM_API_KEY")
    llm_base_url = os.environ.get("LLM_API_BASE_URL")
    llm_model = os.environ.get("LLM_MODEL")

    if not llm_api_key or not llm_base_url or not llm_model:
        raise HTTPException(status_code=500, detail="LLM API 未配置。请设置 LLM_API_KEY, LLM_API_BASE_URL, LLM_MODEL 环境变量")

    all_prompts = []
    asset_results = []  # [{name, type, category, prompts: []}]
    count = req.count or 1

    for idx, asset in enumerate(req.assets):
        # 自动分类：关键词推断兜底
        category = _auto_classify(asset.name, asset.desc, asset.type)
        image_type = "场景图" if category == "场景" else "人物立绘"
        if category == "场景":
            system_prompt, user_template = _load_prompt_md("expand_prompt_scence")
        else:
            system_prompt, user_template = _load_prompt_md("expand_prompt_person")

        # 清理描述：去除"用途"段落（非视觉信息，会干扰LLM）
        desc = asset.desc or asset.name
        if desc and "用途" in desc:
            desc = re.split(r'\n\s*用途[：:]', desc)[0].strip()

        print(f"[BATCH-EXPAND] [{idx+1}/{len(req.assets)}] 处理: {asset.name} (声明类型={asset.type}, 分类={category}, 描述长度={len(desc)})")

        user_prompt = user_template \
            .replace("{description}", desc or "无") \
            .replace("{image_type}", image_type) \
            .replace("{composition}", asset.composition or "无") \
            .replace("{lighting}", asset.lighting or "无") \
            .replace("{style}", asset.style or "无") \
            .replace("{count}", str(count))

        full_prompt = f"[System Instructions]\n{system_prompt}\n\n[User Request]\n{user_prompt}"
        print(f"[BATCH-EXPAND] ─── {asset.name} 完整发送给LLM的内容 ───")
        print(full_prompt)
        print(f"[BATCH-EXPAND] ─── 内容结束 ───")

        asset_prompts = []
        try:
            async with httpx.AsyncClient(timeout=480) as client:
                resp = await client.post(
                    f"{llm_base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {llm_api_key}", "Content-Type": "application/json"},
                    json={
                        "model": llm_model,
                        "messages": [
                            {"role": "user", "content": f"[System Instructions]\n{system_prompt}\n\n[User Request]\n{user_prompt}"},
                        ],
                    },
                )

            print(f"[BATCH-EXPAND] {asset.name} LLM status={resp.status_code}")

            if resp.status_code != 200:
                print(f"[BATCH-EXPAND] {asset.name} LLM 调用失败: status={resp.status_code} body={resp.text[:300]}")
                asset_results.append({"name": asset.name, "type": asset.type, "category": category, "prompts": [], "error": f"LLM status={resp.status_code}"})
                continue

            content = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            print(f"[BATCH-EXPAND] {asset.name} LLM 返回内容长度={len(content)} 摘要={content[:100]}")

            stripped = re.sub(r"```(?:json)?\s*", "", content)
            stripped = re.sub(r"\s*```", "", stripped)

            json_match = re.search(r"\[[\s\S]*\]", stripped)
            if not json_match:
                print(f"[BATCH-EXPAND] {asset.name} 未找到 JSON 数组，跳过")
                asset_results.append({"name": asset.name, "type": asset.type, "category": category, "prompts": [], "error": "未找到JSON数组"})
                continue

            raw = json_match.group(0)
            try:
                prompts = json.loads(raw)
            except json.JSONDecodeError:
                fixed = ""
                in_str = False
                i = 0
                while i < len(raw):
                    ch = raw[i]
                    if ch == "\\" and in_str:
                        fixed += ch + (raw[i + 1] if i + 1 < len(raw) else "")
                        i += 2
                        continue
                    if ch == '"':
                        in_str = not in_str
                    if in_str and ch in ("\n", "\r"):
                        fixed += "\\n"
                        i += 1
                        continue
                    fixed += ch
                    i += 1
                try:
                    prompts = json.loads(fixed)
                except json.JSONDecodeError as fix_err:
                    print(f"[BATCH-EXPAND] {asset.name} JSON 解析失败（修复后仍异常）: {fix_err}")
                    asset_results.append({"name": asset.name, "type": asset.type, "category": category, "prompts": [], "error": "JSON解析失败"})
                    continue

            if isinstance(prompts, list):
                print(f"[BATCH-EXPAND] {asset.name} 成功解析 {len(prompts)} 条提示词")
                asset_prompts = [str(p) for p in prompts]
                for p in asset_prompts:
                    all_prompts.append(f"[{asset.name}] {p}")
            else:
                print(f"[BATCH-EXPAND] {asset.name} 解析结果非数组，跳过")
        except Exception as e:
            print(f"[BATCH-EXPAND] {asset.name} 异常: {type(e).__name__}: {e}")
            asset_results.append({"name": asset.name, "type": asset.type, "category": category, "prompts": [], "error": str(e)})
            continue

        asset_results.append({"name": asset.name, "type": asset.type, "category": category, "prompts": asset_prompts})

    if not all_prompts:
        raise HTTPException(status_code=502, detail="所有资产生成提示词失败")

    # 按类别分组
    grouped_by_type = {}
    for ar in asset_results:
        cat = ar["category"]
        if cat not in grouped_by_type:
            grouped_by_type[cat] = {"category": cat, "label": "👤 人物立绘" if cat == "人物" else "🏞️ 场景图", "assets": []}
        grouped_by_type[cat]["assets"].append(ar)

    return PromptExpandResponse(
        prompts=all_prompts,
        grouped=list(grouped_by_type.values()),
    )


@app.post("/v1/upload")
async def upload_file(file: UploadFile = File(...)):
    ext = os.path.splitext(file.filename or "upload.png")[1] or ".png"
    filename = f"ref_{uuid.uuid4().hex[:8]}{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)

    content = await file.read()
    with open(filepath, "wb") as f:
        f.write(content)

    return {"path": filepath, "filename": filename}


@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    html_path = os.path.join(os.path.dirname(__file__), "index.html")
    if not os.path.exists(html_path):
        raise HTTPException(status_code=404, detail="前端页面未找到")
    with open(html_path, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.on_event("shutdown")
async def shutdown():
    global _auth
    if _auth:
        await _auth.close()
        _auth = None


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    import uvicorn
    port = int(os.environ.get("SERVER_PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
