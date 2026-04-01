from __future__ import annotations

import os
import asyncio
import urllib.request
from typing import Optional, List
from playwright.async_api import Page

from config import (
    HOME_URL, VIDEO_GENERATE_TIMEOUT_MS, PAGE_LOAD_TIMEOUT_MS, OUTPUT_DIR,
)
from auth import JimengAuth
from utils import get_output_path, take_debug_screenshot


# Video generation defaults
DEFAULT_VIDEO_MODEL = "Seedance 2.0"
DEFAULT_VIDEO_RATIO = "9:16"
DEFAULT_VIDEO_DURATION = 5
DEFAULT_VIDEO_REF_MODE = "全能参考"

AVAILABLE_VIDEO_MODELS = [
    "Seedance 2.0 Fast",
    "Seedance 2.0",
    "Seedance 1.5 Pro",
    "Seedance 1.0",
    "Seedance 1.0 Fast",
    "Seedance 1.0 mini",
]
AVAILABLE_VIDEO_RATIOS = ["16:9", "9:16", "1:1", "4:3", "3:4"]
AVAILABLE_VIDEO_DURATIONS = [5, 10]  # 秒
AVAILABLE_REF_MODES = ["全能参考", "首尾帧", "智能多帧", "主体参考"]


def _active_toolbar(page: Page):
    """返回主工具栏——使用 lv-select 库类名（稳定）而非 CSS module 哈希类名。"""
    # lv-select 是 lemon UI 库的类名，不会随构建哈希变化
    # 找包含 lv-select 的、非 collapsed 的 toolbar
    return page.locator('[class*="toolbar"]:not([class*="collapsed"])').filter(
        has=page.locator('.lv-select')
    ).first


async def _handle_agreement(page: Page):
    """Handle agreement dialog if present."""
    try:
        agree_btn = page.locator('button:has-text("同意")').first
        if await agree_btn.is_visible(timeout=2000):
            await agree_btn.click()
            await asyncio.sleep(2)
    except Exception:
        pass


async def _switch_to_video_mode(page: Page):
    """Switch the mode dropdown to '视频生成'.

    策略：
    1. 等待 toolbar（含 lv-select）出现
    2. 读 select[0] 文字判断当前模式
    3. 如果不是视频模式，通过 dropdown 切换
    4. 如果 toolbar 始终找不到，直接导航到视频生成 URL 再等待
    """
    toolbar = _active_toolbar(page)

    # 等待 toolbar 出现（最多 12s）
    try:
        await toolbar.wait_for(state="visible", timeout=12000)
    except Exception:
        print("[VIDEO] Toolbar not visible after 12s, navigating directly to video/generate URL...")
        try:
            await page.goto(
                "https://jimeng.jianying.com/ai-tool/video/generate",
                timeout=PAGE_LOAD_TIMEOUT_MS,
                wait_until="domcontentloaded",
            )
            await asyncio.sleep(5)
            await _handle_agreement(page)
            # 再等一次 toolbar
            try:
                await toolbar.wait_for(state="visible", timeout=10000)
            except Exception:
                print("[VIDEO] Toolbar still not found after direct navigation, continuing anyway...")
                return
        except Exception as e:
            print(f"[VIDEO] Direct navigation failed: {e}")
            return

    # 读取当前模式
    try:
        select0_text = await toolbar.locator('.lv-select').nth(0).locator('.lv-select-view-selector').inner_text(timeout=5000)
    except Exception:
        print("[VIDEO] Could not read mode selector, continuing...")
        return

    if "视频生成" in select0_text:
        print("[VIDEO] Already in video generation mode.")
        return

    print(f"[VIDEO] Current mode: {select0_text.strip()}, switching to 视频生成...")
    await toolbar.locator('.lv-select').nth(0).locator('.lv-select-view-selector').click()
    await asyncio.sleep(1)
    await page.locator('.lv-select-option:has-text("视频生成")').first.click(timeout=5000)
    await asyncio.sleep(2)
    try:
        verify = await toolbar.locator('.lv-select').nth(0).locator('.lv-select-view-selector').inner_text(timeout=5000)
        print(f"[VIDEO] Mode is now: {verify.strip()}")
    except Exception:
        print("[VIDEO] Mode switch done (could not verify).")


async def _select_video_model(page: Page, model: str = DEFAULT_VIDEO_MODEL):
    """Select video model via toolbar select[1]."""
    toolbar = _active_toolbar(page)
    selector = toolbar.locator('.lv-select').nth(1).locator('.lv-select-view-selector')
    try:
        current = (await selector.inner_text(timeout=5000)).strip()
    except Exception:
        print(f"[VIDEO] Could not read model selector, skipping.")
        return

    if model in current:
        print(f"[VIDEO] Model already set to: {current}")
        return

    print(f"[VIDEO] Selecting model: {model} (current: {current})")
    await selector.click(timeout=5000)
    await asyncio.sleep(1)

    # 精确匹配：优先找以 model 开头的选项（避免 "Seedance 2.0" 匹配到 "Seedance 2.0 Fast"）
    options = page.locator('.lv-select-option')
    count = await options.count()
    clicked = False
    for i in range(count):
        opt = options.nth(i)
        text = (await opt.inner_text()).strip().split('\n')[0].strip()
        if text == model:
            await opt.click(timeout=5000)
            clicked = True
            break
    if not clicked:
        # 回退：has-text 模糊匹配
        await page.locator(f'.lv-select-option:has-text("{model}")').first.click(timeout=5000)

    await asyncio.sleep(1)
    current_after = (await selector.inner_text()).strip()
    print(f"[VIDEO] Model selected: {current_after}")


async def _select_ref_mode(page: Page, ref_mode: str = DEFAULT_VIDEO_REF_MODE):
    """Select reference mode via toolbar select[2] (全能参考 / 首尾帧 / 智能多帧 / 主体参考)."""
    toolbar = _active_toolbar(page)
    selector = toolbar.locator('.lv-select').nth(2).locator('.lv-select-view-selector')
    try:
        current = (await selector.inner_text(timeout=5000)).strip()
    except Exception:
        print(f"[VIDEO] Could not read ref mode selector, skipping.")
        return

    if ref_mode in current:
        print(f"[VIDEO] Ref mode already set to: {current}")
        return

    print(f"[VIDEO] Selecting ref mode: {ref_mode} (current: {current})")
    await selector.click(timeout=5000)
    await asyncio.sleep(1)
    await page.locator(f'.lv-select-option:has-text("{ref_mode}")').first.click(timeout=5000)
    await asyncio.sleep(1)
    current_after = (await selector.inner_text()).strip()
    print(f"[VIDEO] Ref mode selected: {current_after}")


async def _select_video_duration(page: Page, duration: int = DEFAULT_VIDEO_DURATION):
    """Select video duration via toolbar select[3]."""
    toolbar = _active_toolbar(page)
    selector = toolbar.locator('.lv-select').nth(3).locator('.lv-select-view-selector')
    try:
        current = (await selector.inner_text(timeout=5000)).strip()
    except Exception:
        print(f"[VIDEO] Could not read duration selector, skipping.")
        return

    duration_str = f"{duration}s"
    if duration_str in current:
        print(f"[VIDEO] Duration already set to: {duration}s")
        return

    print(f"[VIDEO] Selecting duration: {duration}s (current: {current})")
    await selector.click(timeout=5000)
    await asyncio.sleep(1)
    await page.locator(f'.lv-select-option:has-text("{duration_str}")').first.click(timeout=5000)
    await asyncio.sleep(1)
    print(f"[VIDEO] Duration selected: {duration}s")


async def _select_video_ratio(page: Page, ratio: str = DEFAULT_VIDEO_RATIO):
    """Select video aspect ratio via toolbar button."""
    toolbar = _active_toolbar(page)
    ratio_btn = toolbar.locator('button[class*="toolbar-button"]').first

    if await ratio_btn.count() == 0:
        print("[VIDEO] Ratio button not found. Skipping.")
        return

    current_text = (await ratio_btn.inner_text()).strip()
    if ratio in current_text:
        print(f"[VIDEO] Ratio already set to: {ratio}")
        return

    print(f"[VIDEO] Selecting ratio: {ratio} (current: {current_text})")
    await ratio_btn.click(timeout=5000)
    await asyncio.sleep(1)

    option = page.locator(f'[class*="option"]:has-text("{ratio}"), .lv-select-option:has-text("{ratio}")').first
    if await option.count() > 0:
        await option.click(timeout=5000)
        await asyncio.sleep(1)
        print(f"[VIDEO] Ratio selected: {ratio}")
    else:
        print(f"[VIDEO] Ratio option not found: {ratio}")
        await page.keyboard.press("Escape")


def _parse_image_paths(image_paths: List[str]) -> tuple[List[str], dict]:
    """解析 image_paths，支持两种格式：
    - 普通路径："/path/to/img.png"  → key 默认用文件名（不含扩展名）
    - 带映射：  "key:/path/to/img.png" 或 "key:相对路径.png"

    路径解析规则（按优先级）：
    1. 绝对路径且文件存在 → 直接使用
    2. 相对于 CWD 存在 → 使用
    3. 相对于脚本所在目录存在 → 使用
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))

    def resolve_path(p: str) -> str:
        # 绝对路径且存在
        if os.path.isabs(p) and os.path.exists(p):
            return p
        # 相对于 CWD
        cwd_path = os.path.abspath(p)
        if os.path.exists(cwd_path):
            return cwd_path
        # 相对于脚本目录（去掉开头的 /）
        script_rel = os.path.join(script_dir, p.lstrip("/"))
        if os.path.exists(script_rel):
            return script_rel
        # 都找不到，返回 cwd_path 让外层打印警告
        return cwd_path

    ordered = []  # [(key, abs_path), ...]
    for entry in image_paths:
        if ":" in entry and not entry.startswith("/") and not entry.startswith("."):
            sep = entry.index(":")
            key = entry[:sep].strip()
            path = entry[sep + 1:].strip()
        else:
            path = entry
            key = os.path.splitext(os.path.basename(path))[0]

        ap = resolve_path(path)
        if not os.path.exists(ap):
            print(f"[VIDEO] WARNING: Reference file not found: {ap}")
            continue
        ordered.append((key, ap))

    abs_paths = [ap for _, ap in ordered]
    key_to_ref = {key: f"图片{i + 1}" for i, (key, _) in enumerate(ordered)}
    return abs_paths, key_to_ref


async def _upload_reference_images(page: Page, abs_paths: List[str]):
    """Upload reference images via the multi-file input in 全能参考 mode."""
    if not abs_paths:
        return

    print(f"[VIDEO] Uploading {len(abs_paths)} reference file(s)...")

    # 优先找支持多文件的 input（全能参考模式）
    # 次选：任意 file-input class 的 input
    # 如果只找到单文件 input，逐一上传
    multi_input = page.locator('input[type="file"][multiple]').first
    single_input = page.locator('input[type="file"][class*="file-input"]').first

    file_input = None
    is_multiple = False

    try:
        if await multi_input.count() > 0:
            file_input = multi_input
            is_multiple = True
            print("[VIDEO] Found multi-file input.")
    except Exception:
        pass

    if file_input is None:
        try:
            if await single_input.count() > 0:
                file_input = single_input
                is_multiple = False
                print("[VIDEO] Found single-file input (will upload one by one).")
        except Exception:
            pass

    if file_input is None:
        print("[VIDEO] WARNING: No file input found. Skipping reference image upload.")
        return

    if is_multiple:
        await file_input.set_input_files(abs_paths)
        await asyncio.sleep(4)
        print(f"[VIDEO] Uploaded {len(abs_paths)} file(s) at once.")
    else:
        # 单文件 input：只上传第一张（多图需要全能参考模式才支持）
        print(f"[VIDEO] Single-file mode: uploading first image only ({abs_paths[0]})")
        await file_input.set_input_files(abs_paths[0])
        await asyncio.sleep(4)
        print("[VIDEO] Uploaded 1 reference file.")


async def _select_at_mention(page: Page, ref_name: str) -> bool:
    """从 @ 触发的下拉菜单中精确选择指定的引用名称（如"图片1"）。

    使用 JavaScript 遍历选项文本精确匹配，避免 has-text 的模糊匹配问题。
    Returns True if successfully selected.
    """
    popup = page.locator('.lv-select-popup')
    try:
        await popup.wait_for(state="visible", timeout=3000)
    except Exception:
        print(f"[VIDEO] @ dropdown not visible for {ref_name}")
        return False

    # 用 JS 精确匹配选项文本，传入 refName 作为参数避免 f-string 转义问题
    clicked = await page.evaluate("""(refName) => {
        const options = document.querySelectorAll('.lv-select-popup .lv-select-option');
        for (const opt of options) {
            const spans = opt.querySelectorAll('span');
            for (const span of spans) {
                if (span.children.length === 0 && span.innerText && span.innerText.trim() === refName) {
                    opt.click();
                    return true;
                }
            }
            const text = opt.innerText ? opt.innerText.trim() : '';
            if (text === refName || text.startsWith(refName + '\\n')) {
                opt.click();
                return true;
            }
        }
        return false;
    }""", ref_name)

    if clicked:
        await asyncio.sleep(0.5)
        print(f"[VIDEO] Selected @{ref_name} from dropdown.")
        return True

    print(f"[VIDEO] Option '{ref_name}' not found in dropdown, available: " +
          str(await page.evaluate("""() => Array.from(document.querySelectorAll('.lv-select-popup .lv-select-option')).map(o => o.innerText?.trim())""")))
    return False


async def _input_prompt(page: Page, prompt: str, key_to_ref: Optional[dict] = None):
    """Input prompt into the ProseMirror editor.

    如果 key_to_ref 不为空，将 prompt 中的 @key 替换为实际的 @图片N 节点引用：
    输入 @ → 等下拉出现 → JS 精确点击对应图片选项 → 继续输入文字。

    无 key_to_ref 时直接输入文本。
    """
    import re

    # 找到全能参考模式下的主编辑器（第一个可见的、包含 placeholder 提示 "调用参考内容" 的）
    # 探测结果：index=0 是带参考提示的编辑器，index=1 是空的小编辑器
    editor = page.locator('div.tiptap.ProseMirror[contenteditable="true"]').first
    await editor.click()
    await asyncio.sleep(0.3)
    await page.keyboard.press("Meta+a")
    await page.keyboard.press("Backspace")
    await asyncio.sleep(0.3)

    if not key_to_ref:
        # keyboard.type 不处理 \n，需要拆分后用 Shift+Enter 换行
        lines = prompt.split("\n")
        for i, line in enumerate(lines):
            if line:
                await page.keyboard.type(line, delay=20)
            if i < len(lines) - 1:
                await page.keyboard.press("Shift+Enter")
        await asyncio.sleep(0.5)
        print(f"[VIDEO] Prompt entered: {prompt[:60]}...")
        return

    # 将 prompt 按 @key 拆分为文本片段和引用片段
    keys_pattern = "|".join(re.escape(k) for k in key_to_ref.keys())
    pattern = re.compile(r"@(" + keys_pattern + r")")
    parts: list = []
    last = 0
    for m in pattern.finditer(prompt):
        if m.start() > last:
            parts.append(prompt[last:m.start()])
        parts.append((m.group(1),))  # tuple 标记为引用
        last = m.end()
    if last < len(prompt):
        parts.append(prompt[last:])

    print(f"[VIDEO] Prompt parts: {parts}")

    for part in parts:
        if isinstance(part, tuple):
            key = part[0]
            ref_name = key_to_ref[key]
            print(f"[VIDEO] Inserting @{ref_name} (key={key})...")
            await page.keyboard.type("@", delay=50)
            await asyncio.sleep(1.5)
            if not await _select_at_mention(page, ref_name):
                # 回退：输入名称后按 Enter 或 Escape 关闭
                await page.keyboard.type(ref_name, delay=30)
                await asyncio.sleep(0.3)
                await page.keyboard.press("Escape")
            await asyncio.sleep(0.3)
        else:
            if part:
                lines = part.split("\n")
                for i, line in enumerate(lines):
                    if line:
                        await page.keyboard.type(line, delay=20)
                    if i < len(lines) - 1:
                        await page.keyboard.press("Shift+Enter")
                await asyncio.sleep(0.2)

    await asyncio.sleep(0.5)
    print(f"[VIDEO] Prompt entered with mentions: {prompt[:60]}...")


async def _click_submit(page: Page) -> bool:
    """Click the submit button."""
    submit_btns = page.locator('button[class*="submit-button"]')
    count = await submit_btns.count()
    # 优先点击可见且未 disabled、未 collapsed 的按钮
    for i in range(count):
        btn = submit_btns.nth(i)
        visible = await btn.is_visible()
        disabled = await btn.get_attribute("disabled")
        cls = await btn.get_attribute("class") or ""
        if visible and disabled is None and "collapsed" not in cls:
            await btn.click()
            return True
    # 回退：强制点击第一个可见的
    for i in range(count):
        btn = submit_btns.nth(i)
        if await btn.is_visible():
            await btn.click(force=True)
            return True
    return False


async def _close_paywall_if_present(page: Page) -> bool:
    """Close subscription/paywall popup if it appears. Returns True if closed."""
    try:
        has_paywall = await page.evaluate("""() => {
            const modals = document.querySelectorAll('[class*="modal"], [role="dialog"]');
            for (const m of modals) {
                if (m.offsetParent !== null && m.innerText &&
                    (m.innerText.includes('订阅') || m.innerText.includes('会员'))) return true;
            }
            return false;
        }""")
        if has_paywall:
            print("[VIDEO] Paywall/subscription popup detected, closing...")
            close_btn = page.locator(
                '[role="dialog"] button[class*="close"], '
                '[class*="modal"] button[aria-label="Close"], '
                '[class*="icon-close"]'
            ).first
            if await close_btn.count() > 0:
                await close_btn.click(timeout=3000)
            else:
                await page.keyboard.press("Escape")
            await asyncio.sleep(1)
            return True
    except Exception:
        pass
    return False


async def _wait_for_video_results(page: Page, timeout_ms: int = VIDEO_GENERATE_TIMEOUT_MS) -> List[str]:
    """Wait for video generation to complete and return video src list.

    判断生成完成的条件：
    - 页面不再包含 '生成中'
    - 至少有一个 <video> 的 src 是真实 CDN 链接（非空、非 blob:）
    """
    for i in range(30):
        await asyncio.sleep(1)
        await _handle_agreement(page)
        if await _close_paywall_if_present(page):
            print("[VIDEO] Paywall closed. Generation may have been cancelled.")
            return []
        if "generate" in page.url:
            print(f"[VIDEO] Entered generate page: {page.url}")
            break

    if "generate" not in page.url:
        print(f"[VIDEO] WARNING: Did not navigate to generate page. URL: {page.url}")

    max_checks = timeout_ms // 5000
    for i in range(max_checks):
        await asyncio.sleep(5)
        status = await page.evaluate("""() => {
            const text = document.body.innerText;
            const isGenerating = text.includes('生成中');
            const videos = document.querySelectorAll('video');
            const allSrcs = [];
            const realSrcs = [];
            for (const v of videos) {
                const src = v.src || (v.querySelector('source') && v.querySelector('source').src) || '';
                if (src) allSrcs.push(src);
                if (src && !src.startsWith('blob:') && src.startsWith('http')) {
                    realSrcs.push(src);
                }
            }
            return {isGenerating, videoCount: videos.length, allSrcs, realSrcs};
        }""")

        if i % 6 == 0:
            print(f"[VIDEO] [{i*5}s] generating={status['isGenerating']}, "
                  f"video_tags={status['videoCount']}, real_srcs={len(status['realSrcs'])}")

        # 真正完成：不在生成中 且 有真实 CDN src
        if not status['isGenerating'] and len(status['realSrcs']) > 0:
            print(f"[VIDEO] Generation complete! Found {len(status['realSrcs'])} real video src(s).")
            return status['realSrcs']

    print(f"[VIDEO] Timed out after {timeout_ms // 1000}s, no real video src found.")
    return []


async def _download_videos(srcs: List[str]) -> List[str]:
    """Download generated videos."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    seen = set()
    unique_srcs = []
    for src in srcs:
        video_id = src.split("?")[0].split("/")[-1] if "/" in src else src
        if video_id not in seen:
            seen.add(video_id)
            unique_srcs.append(src)

    saved = []
    for idx, src in enumerate(unique_srcs):
        try:
            path = get_output_path(f"jimeng_video_{idx+1}", "mp4")
            urllib.request.urlretrieve(src, path)
            saved.append(path)
            print(f"[VIDEO] Saved: {path}")
        except Exception as e:
            print(f"[VIDEO] Download failed: {e}")
    return saved


async def generate_video(
    page: Page,
    prompt: str,
    image_paths: Optional[List[str]] = None,
    model: str = DEFAULT_VIDEO_MODEL,
    ratio: str = DEFAULT_VIDEO_RATIO,
    duration: int = DEFAULT_VIDEO_DURATION,
    ref_mode: str = DEFAULT_VIDEO_REF_MODE,
) -> List[str]:
    """Generate video using 视频生成 + 全能参考 mode.

    无论是否有参考图，均走视频生成模式 + Seedance 2.0 + 全能参考。
    有参考图时先上传，再输入提示词提交。

    Args:
        page: Playwright page object
        prompt: Text description for video generation
        image_paths: Optional list of reference image/video/audio paths (up to 12)
        model: Video model name (default: "Seedance 2.0")
        ratio: Aspect ratio (e.g. "16:9", "9:16", "1:1")
        duration: Video duration in seconds (5 or 10)
        ref_mode: Reference mode (default: "全能参考")

    Returns:
        List of saved video file paths
    """
    print("[VIDEO] Navigating to homepage...")
    await page.goto(HOME_URL, timeout=PAGE_LOAD_TIMEOUT_MS, wait_until="domcontentloaded")
    await page.wait_for_load_state("domcontentloaded", timeout=PAGE_LOAD_TIMEOUT_MS)
    await asyncio.sleep(5)
    await _handle_agreement(page)

    # 1. 切换到视频生成模式
    await _switch_to_video_mode(page)

    # 2. 选模型
    await _select_video_model(page, model)

    # 3. 选参考模式（全能参考）
    await _select_ref_mode(page, ref_mode)

    # 4. 选时长 / 比例
    await _select_video_duration(page, duration)
    await _select_video_ratio(page, ratio)

    # 5. 解析参考图路径并建立 key→引用名 映射
    key_to_ref: dict = {}
    if image_paths:
        abs_paths, key_to_ref = _parse_image_paths(image_paths)
        if abs_paths:
            await _upload_reference_images(page, abs_paths)
            print(f"[VIDEO] key→ref mapping: {key_to_ref}")

    # 6. 输入提示词（含 @ 引用替换）
    print(f"[VIDEO] Entering prompt: {prompt[:60]}...")
    await _input_prompt(page, prompt, key_to_ref or None)

    # 7. 提交
    print("[VIDEO] Submitting...")
    if not await _click_submit(page):
        print("[VIDEO] Could not find submit button!")
        return []

    await asyncio.sleep(2)
    await _handle_agreement(page)

    # 8. 等待生成
    print(f"[VIDEO] Waiting for video generation (up to {VIDEO_GENERATE_TIMEOUT_MS // 1000}s)...")
    srcs = await _wait_for_video_results(page)

    if not srcs:
        print("[VIDEO] No video results found.")
        try:
            await take_debug_screenshot(page, "no_video_result")
        except Exception:
            pass
        return []

    # 9. 下载视频
    results = await _download_videos(srcs)
    print(f"[VIDEO] Done! Saved {len(results)} video(s).")
    return results


async def run_text_to_video(
    prompt: str,
    image_paths: Optional[List[str]] = None,
    model: str = DEFAULT_VIDEO_MODEL,
    ratio: str = DEFAULT_VIDEO_RATIO,
    duration: int = DEFAULT_VIDEO_DURATION,
    ref_mode: str = DEFAULT_VIDEO_REF_MODE,
    headless: bool = False,
) -> List[str]:
    """Entry point for text-to-video generation.

    Args:
        prompt: Text description for video generation
        image_paths: Optional list of reference image/video/audio paths
        model: Video model name (default: "Seedance 2.0")
        ratio: Aspect ratio
        duration: Video duration in seconds
        ref_mode: Reference mode (default: "全能参考")
        headless: Run browser in headless mode

    Returns:
        List of saved video file paths
    """
    async with JimengAuth(headless=headless) as auth:
        if not await auth.ensure_logged_in():
            print("[VIDEO] Failed to login.")
            return []
        return await generate_video(auth.page, prompt, image_paths, model, ratio, duration, ref_mode)


if __name__ == "__main__":
    import sys
    prompt = sys.argv[1] if len(sys.argv) > 1 else "a cat walking on the beach, cinematic"
    asyncio.run(run_text_to_video(prompt))
