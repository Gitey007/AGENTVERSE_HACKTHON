"""
The Certificate Agent — Deterministic Video Encoding Engine (Phase 5)
HackIndia PS-01

Deterministic frame-by-frame stepping using window.certAnim.seek(ms) piped into FFmpeg.
Strict 3 MB file size limit with automatic re-encoding ladder.
Specifications:
- 1280x720, 30 fps, H.264 (libx264), yuv420p, +faststart, no audio.
- Length: 8.0s intro + 4.0s idle loop + 0.6s fade-to-paper = 12.6s (378 frames at 30 fps).
- Hard timeouts: 20s navigation, 10s mandala wait (continue anyway), progress printed every 50 frames.
"""

import os
import sys
import shutil
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any, Callable
from playwright.sync_api import sync_playwright

MAX_FILE_SIZE_BYTES = 3 * 1024 * 1024          # 3.0 MB hard limit
RETRY_THRESHOLD_BYTES = int(2.8 * 1024 * 1024)   # 2.8 MB retry threshold
TIMEOUT_PAGE_GOTO_MS = 20000          # 20s
TIMEOUT_MANDALA_WAIT_MS = 10000       # 10s


def get_ffmpeg_binary() -> Optional[str]:
    """Finds available FFmpeg binary: imageio-ffmpeg, system PATH, or local fallbacks."""
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except ImportError:
        pass

    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        pw_ffmpeg = Path(local_app_data) / "ms-playwright"
        if pw_ffmpeg.exists():
            for f in pw_ffmpeg.glob("**/ffmpeg*.exe"):
                if f.is_file():
                    return str(f)

    return None


def run_ffmpeg_pipe(
    ffmpeg_bin: str,
    output_path: Path,
    fps: int,
    bitrate_k: int,
    width: int,
    height: int,
    frame_generator
) -> int:
    """
    Spawns FFmpeg in stdin image2pipe mode and feeds PNG frames sequentially.
    Returns the resulting file size in bytes.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_output = output_path.with_suffix(".tmp.mp4")

    cmd = [
        ffmpeg_bin, "-y",
        "-f", "image2pipe",
        "-r", str(fps),
        "-c:v", "png",
        "-i", "-",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "medium",
        "-b:v", f"{bitrate_k}k",
        "-maxrate", f"{int(bitrate_k * 1.25)}k",
        "-bufsize", f"{bitrate_k * 2}k",
        "-movflags", "+faststart",
        "-an",
        str(temp_output)
    ]

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )

    try:
        for png_bytes in frame_generator():
            proc.stdin.write(png_bytes)
        proc.stdin.close()
    except Exception as e:
        proc.kill()
        if temp_output.exists():
            temp_output.unlink(missing_ok=True)
        raise RuntimeError(f"Error streaming frames to FFmpeg: {e}") from e

    stdout, stderr = proc.communicate()
    if proc.returncode != 0:
        err_msg = stderr.decode("utf-8", errors="replace") if stderr else "Unknown error"
        if temp_output.exists():
            temp_output.unlink(missing_ok=True)
        raise RuntimeError(f"FFmpeg encoding failed (exit code {proc.returncode}): {err_msg[:500]}")

    if not temp_output.exists():
        raise RuntimeError("FFmpeg completed but output video file was not generated.")

    size = temp_output.stat().st_size
    temp_output.replace(output_path)
    return size


def encode_certificate_video(
    html_content: str,
    output_path: str,
    static_dir: Optional[str] = None,
    fps: int = 30,
    total_duration_s: float = 12.6,
    initial_bitrate_k: int = 1800,
    initial_width: int = 1280,
    initial_height: int = 720,
    verbose: bool = True
) -> Dict[str, Any]:
    """
    Renders deterministic certificate animation frames and encodes to H.264 MP4.
    Prints progress every 50 frames.
    """
    ffmpeg_bin = get_ffmpeg_binary()
    if not ffmpeg_bin:
        raise RuntimeError(
            "FFmpeg executable not found. Please install imageio-ffmpeg via 'pip install imageio-ffmpeg' "
            "or ensure ffmpeg is on your system PATH."
        )

    out_file = Path(output_path)
    static_path = Path(static_dir) if static_dir else (Path(__file__).resolve().parent.parent / "frontend" / "static")

    # Fallback ladder definitions: (bitrate_k, width, height, fps)
    ladder = [
        (initial_bitrate_k, initial_width, initial_height, fps), # 1800k @ 1280x720, 30fps
        (1200, 1280, 720, 30),                                   # 1200k @ 1280x720, 30fps
        (900, 960, 540, 30),                                     # 900k  @ 960x540, 30fps
        (700, 960, 540, 24),                                     # 700k  @ 960x540, 24fps
    ]

    last_size = 0
    chosen_meta = {}

    for step_idx, (bitrate, w, h, target_fps) in enumerate(ladder):
        total_frames = int(round(total_duration_s * target_fps))
        frame_interval_ms = 1000.0 / target_fps

        if verbose and step_idx > 0:
            print(f"   [Ladder Step {step_idx}] Retrying encode at {bitrate}k ({w}x{h} @ {target_fps}fps)...")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": w, "height": h})
            page.set_default_navigation_timeout(TIMEOUT_PAGE_GOTO_MS)
            page.set_default_timeout(TIMEOUT_PAGE_GOTO_MS)

            def handle_route(route):
                url = route.request.url
                if url.startswith("http://local-cert/static/") or "/static/" in url:
                    rel = url.split("/static/")[1].split("?")[0]
                    fpath = static_path / rel
                    if fpath.exists():
                        route.fulfill(path=str(fpath))
                        return
                elif url == "http://local-cert/" or url.startswith("http://local-cert/?"):
                    route.fulfill(body=html_content, content_type="text/html; charset=utf-8")
                    return
                # Abort any external network calls
                route.abort()

            page.route("**/*", handle_route)
            page.goto("http://local-cert/?autoplay=0&export=1", timeout=TIMEOUT_PAGE_GOTO_MS, wait_until="domcontentloaded")

            # Wait for mandala SVG (max 10s, continue anyway if timeout)
            try:
                page.wait_for_selector(".mandala-svg", timeout=TIMEOUT_MANDALA_WAIT_MS)
            except Exception as e:
                if verbose:
                    print(f"   [Warning] Mandala SVG wait timed out after {TIMEOUT_MANDALA_WAIT_MS/1000}s ({e}). Continuing...")

            page.wait_for_timeout(200)

            def frame_generator():
                for i in range(total_frames):
                    seek_ms = int(round(i * frame_interval_ms))
                    page.evaluate(f"window.certAnim.seek({seek_ms})")
                    shot = page.screenshot(type="png")
                    if verbose and (i == 0 or (i + 1) % 50 == 0 or i == total_frames - 1):
                        progress_pct = ((i + 1) / total_frames) * 100
                        print(f"   [Video Progress] Frame {i+1}/{total_frames} ({progress_pct:.1f}%) seek={seek_ms}ms")
                    yield shot

            last_size = run_ffmpeg_pipe(
                ffmpeg_bin=ffmpeg_bin,
                output_path=out_file,
                fps=target_fps,
                bitrate_k=bitrate,
                width=w,
                height=h,
                frame_generator=frame_generator
            )
            browser.close()

        chosen_meta = {
            "path": str(out_file),
            "size_bytes": last_size,
            "size_mb": round(last_size / (1024 * 1024), 2),
            "duration": total_duration_s,
            "fps": target_fps,
            "width": w,
            "height": h,
            "bitrate_k": bitrate,
            "ladder_step": step_idx
        }

        # If comfortably under limit, stop ladder
        if last_size <= RETRY_THRESHOLD_BYTES:
            break

    if last_size > MAX_FILE_SIZE_BYTES:
        raise ValueError(
            f"Encoded video file size ({last_size} bytes / {last_size / (1024*1024):.2f} MB) "
            f"exceeds hard limit of 3 MB even after ladder downscaling."
        )

    return chosen_meta
