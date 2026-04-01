import os
import time
import asyncio
from datetime import datetime
from playwright.async_api import Page

from config import OUTPUT_DIR


def ensure_output_dir():
    os.makedirs(OUTPUT_DIR, exist_ok=True)


def generate_filename(prefix: str, ext: str) -> str:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{prefix}_{timestamp}.{ext}"


def get_output_path(prefix: str, ext: str) -> str:
    ensure_output_dir()
    return os.path.join(OUTPUT_DIR, generate_filename(prefix, ext))


async def take_debug_screenshot(page: Page, name: str):
    ensure_output_dir()
    path = os.path.join(OUTPUT_DIR, f"debug_{name}_{int(time.time())}.png")
    await page.screenshot(path=path)
    print(f"[DEBUG] Screenshot saved: {path}")
    return path


async def wait_for_login_success(page: Page, timeout_ms: int = 60_000):
    """Wait until the page shows logged-in state (avatar or user menu appears)."""
    try:
        await page.wait_for_selector(
            '[class*="avatar"], [class*="user-info"], [class*="AccountCenter"]',
            timeout=timeout_ms,
        )
        return True
    except Exception:
        return False


async def download_image_from_element(page: Page, img_element, prefix: str = "image") -> str:
    """Download an image from an img element's src attribute."""
    src = await img_element.get_attribute("src")
    if not src:
        raise ValueError("Image element has no src attribute")

    output_path = get_output_path(prefix, "png")

    if src.startswith("data:"):
        import base64
        data = src.split(",", 1)[1]
        with open(output_path, "wb") as f:
            f.write(base64.b64decode(data))
    else:
        import urllib.request
        urllib.request.urlretrieve(src, output_path)

    print(f"[OK] Image saved: {output_path}")
    return output_path


async def download_video_from_element(page: Page, video_element, prefix: str = "video") -> str:
    """Download a video from a video element's src attribute."""
    src = await video_element.get_attribute("src")
    if not src:
        source = video_element.locator("source").first
        src = await source.get_attribute("src")
    if not src:
        raise ValueError("Video element has no src attribute")

    output_path = get_output_path(prefix, "mp4")

    import urllib.request
    urllib.request.urlretrieve(src, output_path)

    print(f"[OK] Video saved: {output_path}")
    return output_path


async def retry_async(func, max_retries: int = 3, delay: float = 2.0):
    """Retry an async function with exponential backoff."""
    for attempt in range(max_retries):
        try:
            return await func()
        except Exception as e:
            if attempt == max_retries - 1:
                raise
            print(f"[RETRY] Attempt {attempt + 1} failed: {e}, retrying in {delay}s...")
            await asyncio.sleep(delay)
            delay *= 2
