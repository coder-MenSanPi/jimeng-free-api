import asyncio
import click

from auth import interactive_login
from text_to_image import run_text_to_image
from text_to_video import run_text_to_video
from config import DEFAULT_IMAGE_MODEL, DEFAULT_IMAGE_RESOLUTION
from text_to_video import DEFAULT_VIDEO_MODEL, DEFAULT_VIDEO_DURATION


@click.group()
def cli():
    """Jimeng AI automation tool - text-to-image & Seedance 2.0 video generation."""
    pass


@cli.command()
def login():
    """Open browser for QR code login and save session state."""
    asyncio.run(interactive_login(headless=False))


@cli.command()
@click.option("--prompt", "-p", required=True, help="Image description prompt.")
@click.option("--num", "-n", default=4, help="Number of images to download (max from generation).")
@click.option("--model", "-m", default=DEFAULT_IMAGE_MODEL,
              help="Model name, e.g. '图片5.0 Lite', '图片4.6'.")
@click.option("--resolution", "-R", default=DEFAULT_IMAGE_RESOLUTION,
              help="Resolution: '高清 2K' or '超清 4K'.")
@click.option("--ref-image", "-r", multiple=True, default=None,
              help="Reference image path(s). Can be specified multiple times.")
@click.option("--headless", is_flag=True, default=False, help="Run browser in headless mode.")
def image(prompt, num, model, resolution, ref_image, headless):
    """Generate images from text prompt, optionally with reference images."""
    image_paths = list(ref_image) if ref_image else None
    print(f"[CLI] Text-to-Image: prompt='{prompt}', model={model}, resolution={resolution}, num={num}")
    if image_paths:
        print(f"[CLI] Reference images: {image_paths}")
    paths = asyncio.run(run_text_to_image(prompt, num, model, resolution, image_paths, headless))
    if paths:
        print(f"\n[CLI] Generated {len(paths)} image(s):")
        for p in paths:
            print(f"  -> {p}")
    else:
        print("\n[CLI] No images generated.")


@cli.command()
@click.option("--prompt", "-p", required=True, help="Video description prompt.")
@click.option("--image", "-i", "image_paths", multiple=True, default=None,
              help="Reference file path(s). Supports two formats:\n"
                   "  plain path:   /path/to/img.png\n"
                   "  mapped:       uuid:/path/to/img.png  (to use @uuid in prompt)")
@click.option("--model", "-m", default=DEFAULT_VIDEO_MODEL, help="Video model: 'Seedance 2.0' or 'Seedance 1.0'.")
@click.option("--ratio", "-r", default="16:9", help="Aspect ratio: 16:9, 9:16, 1:1")
@click.option("--duration", "-d", default=DEFAULT_VIDEO_DURATION, help="Video duration in seconds (5 or 10).")
@click.option("--headless", is_flag=True, default=False, help="Run browser in headless mode.")
def video(prompt, image_paths, model, ratio, duration, headless):
    """Generate video using Seedance 2.0. Supports multiple reference images."""
    image_list = list(image_paths) if image_paths else None
    print(f"[CLI] Text-to-Video: prompt='{prompt}', model={model}, ratio={ratio}, duration={duration}s")
    if image_list:
        print(f"[CLI] Reference images: {image_list}")
    paths = asyncio.run(run_text_to_video(prompt, image_list, model, ratio, duration, headless=headless))
    if paths:
        print(f"\n[CLI] Generated {len(paths)} video(s):")
        for p in paths:
            print(f"  -> {p}")
    else:
        print("\n[CLI] No videos generated.")


if __name__ == "__main__":
    cli()
