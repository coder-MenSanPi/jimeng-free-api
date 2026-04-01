from __future__ import annotations

import asyncio
import os
from typing import Optional, List
from playwright.async_api import Page

from config import (
    HOME_URL, PAGE_LOAD_TIMEOUT_MS, OUTPUT_DIR,
    DEFAULT_IMAGE_MODEL, DEFAULT_IMAGE_RESOLUTION,
)
from auth import JimengAuth
from utils import take_debug_screenshot


async def _handle_agreement(page: Page):
    try:
        agree_btn = page.locator('button:has-text("同意")').first
        if await agree_btn.is_visible(timeout=2000):
            await agree_btn.click()
            await asyncio.sleep(2)
    except Exception:
        pass


async def _switch_to_image_mode(page: Page):
    """Switch mode dropdown to '图片生成'."""
    toolbar_text = await page.evaluate("""() => {
        const els = document.querySelectorAll('.lv-select-view-selector');
        return Array.from(els).map(e => e.innerText?.trim());
    }""")

    if any("图片生成" in t for t in toolbar_text):
        print("[IMAGE] Already in image generation mode.")
        return

    print("[IMAGE] Switching to image generation mode...")
    select = page.locator('.lv-select-view-selector').first
    await select.click()
    await asyncio.sleep(1)

    option = page.locator('.lv-select-option:has-text("图片生成")').first
    await option.click(timeout=5000)
    await asyncio.sleep(2)

    verify = await page.evaluate("""() => {
        const el = document.querySelector('.lv-select-view-selector');
        return el ? el.innerText?.trim() : '';
    }""")
    print(f"[IMAGE] Mode is now: {verify}")


async def _select_model(page: Page, model: str):
    """Select image generation model."""
    selects = page.locator('[class*="toolbar"] .lv-select[class*="toolbar-select"]')
    count = await selects.count()
    if count < 2:
        print(f"[IMAGE] Model selector not found (only {count} selects). Skipping.")
        return

    model_select = selects.nth(1)
    current = (await model_select.inner_text()).strip()

    if current == model:
        print(f"[IMAGE] Model already set to: {model}")
        return

    print(f"[IMAGE] Selecting model: {model} (current: {current})")
    await model_select.locator('.lv-select-view-selector').click(timeout=5000)
    await asyncio.sleep(1)

    option = page.locator(f'.lv-select-option:has-text("{model}")').first
    await option.click(timeout=5000)
    await asyncio.sleep(1)
    print(f"[IMAGE] Model selected: {model}")


async def _select_resolution(page: Page, resolution: str):
    """Select resolution."""
    current_res = await page.evaluate("""() => {
        const el = document.querySelector('[class*="toolbar"] [class*="commercial-content"]');
        return el ? el.innerText?.trim() : '';
    }""")

    if current_res == resolution:
        print(f"[IMAGE] Resolution already set to: {resolution}")
        return

    print(f"[IMAGE] Selecting resolution: {resolution} (current: {current_res})")
    res_btn = page.locator('[class*="toolbar"] button[class*="toolbar-button"]:has-text("比例")').first
    await res_btn.click(timeout=5000)
    await asyncio.sleep(1)

    option = page.locator(f'[class*="option-container"]:has-text("{resolution}")').first
    await option.click(timeout=5000)
    await asyncio.sleep(1)
    print(f"[IMAGE] Resolution selected: {resolution}")


async def _upload_reference_images(page: Page, image_paths: List[str]):
    """Upload reference images."""
    abs_paths = []
    for p in image_paths:
        ap = os.path.abspath(p)
        if not os.path.exists(ap):
            print(f"[IMAGE] WARNING: Reference image not found: {ap}")
            continue
        abs_paths.append(ap)

    if not abs_paths:
        return

    print(f"[IMAGE] Uploading {len(abs_paths)} reference image(s)...")
    file_input = page.locator('input[type="file"][class*="file-input"]').first
    await file_input.set_input_files(abs_paths)
    await asyncio.sleep(3)
    print(f"[IMAGE] Reference images uploaded.")


async def _input_prompt(page: Page, prompt: str):
    editor = page.locator('div.tiptap.ProseMirror[contenteditable="true"]').first
    await editor.click()
    await asyncio.sleep(0.3)
    await page.keyboard.press("Meta+a")
    await page.keyboard.press("Backspace")
    await asyncio.sleep(0.3)
    await page.keyboard.type(prompt, delay=20)
    await asyncio.sleep(0.5)


async def _click_submit(page: Page) -> bool:
    submit_btns = page.locator('button[class*="submit-button"]')
    count = await submit_btns.count()
    for i in range(count):
        btn = submit_btns.nth(i)
        visible = await btn.is_visible()
        disabled = await btn.get_attribute("disabled")
        cls = await btn.get_attribute("class") or ""
        if visible and disabled is None and "collapsed" not in cls:
            await btn.click()
            return True
    for i in range(count):
        btn = submit_btns.nth(i)
        if await btn.is_visible():
            await btn.click(force=True)
            return True
    return False


async def _close_paywall_if_present(page: Page) -> bool:
    """Close subscription/paywall popup if it appears."""
    try:
        has_paywall = await page.evaluate("""() => {
            const modals = document.querySelectorAll('[class*="modal"], [role="dialog"]');
            for (const m of modals) {
                if (m.offsetParent !== null && m.innerText && m.innerText.includes('订阅')) return true;
            }
            return false;
        }""")
        if has_paywall:
            print("[IMAGE] Paywall/subscription popup detected, closing...")
            close_btn = page.locator('[role="dialog"] button[class*="close"], [class*="modal"] button[aria-label="Close"], [class*="icon-close"]').first
            if await close_btn.count() > 0:
                await close_btn.click(timeout=3000)
            else:
                await page.keyboard.press("Escape")
            await asyncio.sleep(1)
            return True
    except Exception:
        pass
    return False


async def generate_image(
    page: Page,
    prompt: str,
    num_images: int = 4,
    model: str = DEFAULT_IMAGE_MODEL,
    resolution: str = DEFAULT_IMAGE_RESOLUTION,
    image_paths: Optional[List[str]] = None,
) -> List[str]:
    """在即梦官网提交图片生成任务（只提交，不等待结果、不下载图片）。

    用户需自行去即梦官网查看生成结果并手动复制图片。
    返回空列表（不再返回文件路径）。
    """
    print("[IMAGE] ═══════════════════════════════════════")
    print(f"[IMAGE] Prompt: {prompt[:80]}...")
    print(f"[IMAGE] Model: {model}, Resolution: {resolution}")

    print("[IMAGE] Navigating to homepage...")
    await page.goto(HOME_URL, timeout=PAGE_LOAD_TIMEOUT_MS, wait_until="domcontentloaded")
    await page.wait_for_load_state("domcontentloaded", timeout=PAGE_LOAD_TIMEOUT_MS)
    await asyncio.sleep(5)
    await _handle_agreement(page)

    await _switch_to_image_mode(page)
    await _select_model(page, model)
    await _select_resolution(page, resolution)

    if image_paths:
        await _upload_reference_images(page, image_paths)

    print(f"[IMAGE] Entering prompt...")
    await _input_prompt(page, prompt)

    print("[IMAGE] Submitting...")
    if not await _click_submit(page):
        print("[IMAGE] Could not find submit button!")
        raise RuntimeError("未找到提交按钮")

    await asyncio.sleep(2)
    await _handle_agreement(page)
    await _close_paywall_if_present(page)

    print("[IMAGE] ✓ 已提交到即梦，请在即梦官网查看生成结果。")
    print("[IMAGE] ═══════════════════════════════════════")
    # 返回空列表，不再下载图片
    return []


async def run_text_to_image(
    prompt: str,
    num_images: int = 4,
    model: str = DEFAULT_IMAGE_MODEL,
    resolution: str = DEFAULT_IMAGE_RESOLUTION,
    image_paths: Optional[List[str]] = None,
    headless: bool = False,
) -> List[str]:
    async with JimengAuth(headless=headless) as auth:
        if not await auth.ensure_logged_in():
            print("[IMAGE] Failed to login.")
            return []
        return await generate_image(auth.page, prompt, num_images, model, resolution, image_paths)


if __name__ == "__main__":
    import sys
    prompt = sys.argv[1] if len(sys.argv) > 1 else "a cute cat sitting on a cloud"
    asyncio.run(run_text_to_image(prompt))
