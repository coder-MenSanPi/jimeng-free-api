#!/usr/bin/env python3
"""
批量文生图脚本
用法: python batch_generate.py [txt文件路径]
      不传路径则使用脚本顶部 TXT_FILE 配置

txt 格式（每行一条）：
  描述文字                        ← 无参考图
  描述文字|/path/to/ref.png       ← 有参考图，用 | 分隔
"""

import os
import sys
import time
from typing import Optional, List, Tuple
import httpx

# ─── 配置区（按需修改）────────────────────────────────────────
SERVER_URL   = "http://localhost:8000"   # 本地服务地址

TXT_FILE     = "descriptions.txt"        # 描述文件路径

IMAGE_TYPE   = "人物立绘"               # 人物立绘 / 场景图
COMPOSITION  = "半身"                    # 构图
LIGHTING     = "自然光"               # 光影
STYLE        = "2d动漫写实风格"                  # 风格
PROMPT_COUNT = 10                         # 每个描述生成几条提示词

MODEL             = "图片5.0 Lite"      # 模型
RESOLUTION        = "高清 2K"           # 分辨率
IMAGES_PER_PROMPT =  4                 # 每条提示词生成几张图

POLL_INTERVAL = 5    # 轮询间隔（秒）
POLL_TIMEOUT  = 600  # 单个任务最长等待时间（秒）
# ─────────────────────────────────────────────────────────────


def parse_lines(txt_file: str) -> List[Tuple[str, str]]:
    """解析 txt，返回 [(描述, 参考图路径或""), ...]"""
    items = []
    with open(txt_file, "r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, 1):
            line = raw.strip()
            if not line:
                continue
            if "|" in line:
                desc, ref = line.split("|", 1)
                items.append((desc.strip(), ref.strip()))
            else:
                items.append((line, ""))
    return items


def upload_ref_image(client: httpx.Client, image_path: str) -> Optional[str]:
    if not image_path:
        return None
    if not os.path.exists(image_path):
        print(f"  [警告] 参考图不存在，跳过: {image_path}")
        return None
    print(f"  [上传] 参考图: {image_path}")
    with open(image_path, "rb") as f:
        resp = client.post(f"{SERVER_URL}/v1/upload", files={"file": f}, timeout=30)
        resp.raise_for_status()
    server_path = resp.json()["path"]
    print(f"  [上传] 成功 → {server_path}")
    return server_path


def expand_prompts(client: httpx.Client, description: str) -> List[str]:
    resp = client.post(
        f"{SERVER_URL}/v1/prompts/expand",
        json={
            "description": description,
            "image_type":  IMAGE_TYPE,
            "composition": COMPOSITION,
            "lighting":    LIGHTING,
            "style":       STYLE,
            "count":       PROMPT_COUNT,
        },
        timeout=300,
    )
    resp.raise_for_status()
    return resp.json()["prompts"]


def submit_task(client: httpx.Client, prompt: str, ref_path: Optional[str]) -> str:
    body = {
        "prompt":     prompt,
        "n":          IMAGES_PER_PROMPT,
        "model":      MODEL,
        "resolution": RESOLUTION,
    }
    if ref_path:
        body["image_paths"] = [ref_path]
    resp = client.post(f"{SERVER_URL}/v1/images/generations", json=body, timeout=30)
    resp.raise_for_status()
    return resp.json()["task_id"]


def wait_for_task(client: httpx.Client, task_id: str) -> Tuple[str, object]:
    elapsed = 0
    while elapsed < POLL_TIMEOUT:
        resp = client.get(f"{SERVER_URL}/v1/tasks/{task_id}", timeout=10)
        resp.raise_for_status()
        data   = resp.json()
        status = data["status"]
        if status == "completed":
            return "completed", data.get("result")
        if status == "failed":
            return "failed", data.get("error")
        print(f"    等待中... 状态={status}  已等待 {elapsed}s")
        time.sleep(POLL_INTERVAL)
        elapsed += POLL_INTERVAL
    return "timeout", None


def process_line(client: httpx.Client, idx: int, description: str, ref_path: Optional[str]):
    sep = "=" * 60
    print(f"\n{sep}")
    preview = description[:60] + ("..." if len(description) > 60 else "")
    print(f"[{idx}] {preview}")
    print(sep)

    # 生成提示词
    print(f"[{idx}] 生成提示词...")
    try:
        prompts = expand_prompts(client, description)
    except Exception as e:
        print(f"[{idx}] ✗ 提示词生成失败: {e}")
        return
    print(f"[{idx}] ✓ 得到 {len(prompts)} 条提示词")

    # 逐条提交出图并等待
    for p_idx, prompt in enumerate(prompts, 1):
        short = prompt[:80] + ("..." if len(prompt) > 80 else "")
        print(f"\n  [{idx}-{p_idx}] 提示词: {short}")
        try:
            task_id = submit_task(client, prompt, ref_path)
            print(f"  [{idx}-{p_idx}] 已提交 task={task_id[:8]}...")
            status, result = wait_for_task(client, task_id)
            if status == "completed":
                print(f"  [{idx}-{p_idx}] ✓ 出图完成，图片已保存在即梦")
            elif status == "failed":
                print(f"  [{idx}-{p_idx}] ✗ 出图失败: {result}")
            else:
                print(f"  [{idx}-{p_idx}] ✗ 超时（超过 {POLL_TIMEOUT}s）")
        except Exception as e:
            print(f"  [{idx}-{p_idx}] ✗ 出错: {e}")


def main():
    txt_file = sys.argv[1] if len(sys.argv) > 1 else TXT_FILE

    if not os.path.exists(txt_file):
        print(f"错误: 找不到文件 '{txt_file}'")
        print("用法: python batch_generate.py <txt文件路径>")
        sys.exit(1)

    items = parse_lines(txt_file)

    if not items:
        print("文件为空，退出")
        sys.exit(0)

    print(f"读取到 {len(items)} 条描述")
    print(f"参数: {IMAGE_TYPE} | 构图={COMPOSITION} | 光影={LIGHTING} | 风格={STYLE}")
    print(f"每条描述 → {PROMPT_COUNT} 个提示词 → 每个提示词出 {IMAGES_PER_PROMPT} 张图")
    print(f"预计共生成 {len(items) * PROMPT_COUNT * IMAGES_PER_PROMPT} 张图\n")

    with httpx.Client() as client:
        for idx, (desc, ref_image) in enumerate(items, 1):
            ref_path = upload_ref_image(client, ref_image)
            process_line(client, idx, desc, ref_path)

    print(f"\n{'='*60}")
    print(f"全部完成！共处理 {len(items)} 条描述")


if __name__ == "__main__":
    main()
