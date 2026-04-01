import os
import asyncio
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from config import (
    HOME_URL,
    AUTH_STATE_DIR,
    BROWSER_HEADLESS,
    SLOW_MO,
    PAGE_LOAD_TIMEOUT_MS,
)

AUTH_STATE_FILE = os.path.join(AUTH_STATE_DIR, "state.json")
USER_DATA_DIR = os.path.join(AUTH_STATE_DIR, "browser_data")
os.makedirs(AUTH_STATE_DIR, exist_ok=True)


def has_saved_state() -> bool:
    return os.path.exists(AUTH_STATE_FILE) and os.path.getsize(AUTH_STATE_FILE) > 10


class JimengAuth:
    def __init__(self, headless: bool = None):
        self.headless = headless if headless is not None else BROWSER_HEADLESS
        self.playwright = None
        self.browser: Browser = None
        self.context: BrowserContext = None
        self.page: Page = None

    async def start(self):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            slow_mo=SLOW_MO,
        )
        if has_saved_state():
            print("[AUTH] Loading saved login state...")
            self.context = await self.browser.new_context(
                storage_state=AUTH_STATE_FILE,
                viewport={"width": 1440, "height": 900},
                locale="zh-CN",
            )
        else:
            print("[AUTH] No saved state, fresh context...")
            self.context = await self.browser.new_context(
                viewport={"width": 1440, "height": 900},
                locale="zh-CN",
            )
        self.page = await self.context.new_page()
        return self

    async def login(self) -> bool:
        print("[AUTH] Navigating to Jimeng AI...")
        await self.page.goto(HOME_URL, timeout=PAGE_LOAD_TIMEOUT_MS, wait_until="domcontentloaded")
        await self.page.wait_for_load_state("domcontentloaded", timeout=PAGE_LOAD_TIMEOUT_MS)
        await asyncio.sleep(5)

        await self._handle_agreement_dialog()

        if await self._check_logged_in():
            print("[AUTH] Already logged in!")
            await self._save_state()
            return True

        print("[AUTH] Please scan the QR code or login manually in the browser...")
        print("[AUTH] Waiting for login (up to 180 seconds)...")

        for i in range(90):
            await asyncio.sleep(2)
            await self._handle_agreement_dialog()
            if await self._check_logged_in():
                print("[AUTH] Login successful!")
                await self._save_state()
                return True
            if i % 10 == 0 and i > 0:
                print(f"[AUTH] Still waiting... ({i*2}s)")

        print("[AUTH] Login timed out.")
        return False

    async def ensure_logged_in(self) -> bool:
        await self.page.goto(HOME_URL, timeout=PAGE_LOAD_TIMEOUT_MS, wait_until="domcontentloaded")
        await self.page.wait_for_load_state("domcontentloaded", timeout=PAGE_LOAD_TIMEOUT_MS)
        await asyncio.sleep(5)

        await self._handle_agreement_dialog()

        if await self._check_logged_in():
            print("[AUTH] Logged in.")
            return True

        print("[AUTH] Not logged in, starting login flow...")
        if has_saved_state():
            os.remove(AUTH_STATE_FILE)
        return await self.login()

    async def _check_logged_in(self) -> bool:
        """Check login by looking for avatar image with real src (not logo)."""
        try:
            avatar = self.page.locator('img.dreamina-component-avatar')
            if await avatar.count() > 0:
                src = await avatar.first.get_attribute("src")
                if src and ("avatar" in src or "bytedance" in src or "byteimg" in src or "toutiao" in src):
                    return True

            # Fallback: check if sidebar has "资产" (only shows when logged in)
            asset_el = self.page.locator('text=资产')
            if await asset_el.count() > 0 and await asset_el.first.is_visible():
                return True

            return False
        except Exception:
            return False

    async def _handle_agreement_dialog(self):
        try:
            agree_btn = self.page.locator('button:has-text("同意")').first
            if await agree_btn.is_visible(timeout=1000):
                await agree_btn.click()
                print("[AUTH] Clicked agreement dialog.")
                await asyncio.sleep(2)
        except Exception:
            pass

    async def _save_state(self):
        await self.context.storage_state(path=AUTH_STATE_FILE)
        print(f"[AUTH] State saved to {AUTH_STATE_FILE}")

    async def close(self):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
        print("[AUTH] Browser closed.")

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()


async def interactive_login(headless: bool = False):
    async with JimengAuth(headless=headless) as auth:
        success = await auth.login()
        if success:
            print("[AUTH] Login complete. State saved for future use.")
        else:
            print("[AUTH] Login failed.")
        return success


if __name__ == "__main__":
    asyncio.run(interactive_login())
