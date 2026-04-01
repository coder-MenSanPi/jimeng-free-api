import os

BASE_URL = "https://jimeng.jianying.com"
HOME_URL = f"{BASE_URL}/ai-tool/home"

AUTH_STATE_DIR = os.path.join(os.path.dirname(__file__), "auth_state")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")

GENERATE_TIMEOUT_MS = 120_000
VIDEO_GENERATE_TIMEOUT_MS = 300_000
PAGE_LOAD_TIMEOUT_MS = 30_000

BROWSER_HEADLESS = False
SLOW_MO = 100

# Image generation defaults
DEFAULT_IMAGE_MODEL = "图片5.0 Lite"
DEFAULT_IMAGE_RESOLUTION = "超清 4K"

AVAILABLE_IMAGE_MODELS = [
    "图片5.0 Lite",
    "图片4.6",
    "图片 4.5",
    "图片 4.1",
    "图片 4.0",
    "图片 3.1",
    "图片 3.0",
]
AVAILABLE_IMAGE_RESOLUTIONS = ["高清 2K", "超清 4K"]

GENERATION_MODES = ["Agent 模式", "图片生成", "视频生成", "数字人", "配音生成", "动作模仿"]
