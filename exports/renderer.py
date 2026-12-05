"""
The Certificate Agent — Master Export & Rendering Manager (Phase 5)
HackIndia PS-01

Coordinates rendering for:
- 1920x1080 High-Res PNG (Playwright headless Chromium with pure-Python Pillow fallback)
- 1200x630 Social Preview PNG (cream-padded crop matching Open Graph specifications)
- 16:9 PDF (high-resolution single-page vector-fitted document)
- 1280x720 Deterministic Animated MP4 (< 3 MB hard limit)

Features thread-safe concurrency locking, disk caching, hard timeouts, and offline fonts.
"""

import os
import sys
import time
import socket
import hashlib
import threading
import urllib.request
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
from PIL import Image

from django.conf import settings
from django.template.loader import render_to_string
from .video_encoder import encode_certificate_video, get_ffmpeg_binary

# Global concurrency lock to serialize renders and avoid CPU/RAM starvation
RENDER_GLOBAL_LOCK = threading.Lock()
# Per-ID locks to prevent duplicate simultaneous renders of the same certificate
ID_LOCKS: Dict[str, threading.Lock] = {}
ID_LOCKS_GUARD = threading.Lock()

# Hard Timeout Constants
TIMEOUT_PAGE_GOTO_MS = 20000        # 20s
TIMEOUT_MANDALA_WAIT_MS = 10000     # 10s
TIMEOUT_FONTS_WAIT_MS = 10000       # 10s
TIMEOUT_WHOLE_RENDER_SEC = 60       # 60s


def check_dev_server(url: str = "http://127.0.0.1:8000", timeout_sec: float = 1.5) -> Tuple[bool, str]:
    """
    Checks if the Django dev server is reachable on the specified URL.
    Returns (True, "OK") or (False, error_message).
    """
    try:
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout_sec):
            return True, "Reachable"
    except Exception as e:
        return False, f"Django dev server is not reachable at {url} ({e}). Please start it with 'python manage.py runserver'."


def get_id_lock(verification_id: str) -> threading.Lock:
    """Returns or creates a thread lock specific to a certificate ID."""
    with ID_LOCKS_GUARD:
        if verification_id not in ID_LOCKS:
            ID_LOCKS[verification_id] = threading.Lock()
        return ID_LOCKS[verification_id]


def compute_content_hash(cert_data: Dict[str, Any]) -> str:
    """
    Computes a deterministic hash of certificate fields so cached renders
    are automatically invalidated if details change or the certificate is revoked.
    """
    raw = "|".join([
        str(cert_data.get("id", "")),
        str(cert_data.get("name", "")),
        str(cert_data.get("tier", "")),
        str(cert_data.get("rank", "")),
        str(cert_data.get("achievement_line", "")),
        str(cert_data.get("event_name", "")),
        str(cert_data.get("event_date", "")),
        str(cert_data.get("signatory_name", "")),
        str(cert_data.get("is_revoked", False)),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]


def get_export_dir(verification_id: str) -> Path:
    """Returns export directory path under MEDIA_ROOT/exports/<id>/."""
    media_root = Path(getattr(settings, "MEDIA_ROOT", Path(__file__).resolve().parent.parent / "media"))
    export_dir = media_root / "exports" / verification_id
    export_dir.mkdir(parents=True, exist_ok=True)
    return export_dir


def render_html_for_certificate(cert_data: Dict[str, Any]) -> str:
    """Renders the view.html template with export-mode set to True."""
    ctx = dict(cert_data)
    ctx["is_export_mode"] = True
    return render_to_string("certificates/view.html", {"cert": ctx, "request": None})


# ==============================================================================
# PNG RENDERING (HIGH-RES 1920x1080 & SOCIAL 1200x630)
# ==============================================================================

def render_png_export(cert_data: Dict[str, Any], force_rebuild: bool = False, verbose: bool = False) -> str:
    """
    Generates a 1920x1080 PNG certificate snapshot.
    Enforces hard timeouts: 20s navigation, 10s mandala/font wait, 60s total.
    """
    start_time = time.monotonic()
    v_id = cert_data.get("id", "UNKNOWN")
    c_hash = compute_content_hash(cert_data)
    out_dir = get_export_dir(v_id)
    out_path = out_dir / f"cert_{v_id}_{c_hash}_1080p.png"

    if out_path.exists() and not force_rebuild:
        if verbose:
            print(f"   [Cache Hit] Using existing PNG: {out_path.name}")
        return str(out_path)

    id_lock = get_id_lock(v_id)
    with id_lock:
        if out_path.exists() and not force_rebuild:
            return str(out_path)

        with RENDER_GLOBAL_LOCK:
            html = render_html_for_certificate(cert_data)
            static_path = Path(__file__).resolve().parent.parent / "frontend" / "static"

            try:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=True)
                    page = browser.new_page(viewport={"width": 1920, "height": 1080})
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
                            route.fulfill(body=html, content_type="text/html; charset=utf-8")
                            return
                        # Abort any external network calls to guarantee zero stalling
                        route.abort()

                    page.route("**/*", handle_route)
                    page.goto("http://local-cert/?static=1&export=1", timeout=TIMEOUT_PAGE_GOTO_MS, wait_until="domcontentloaded")

                    # Wait for mandala SVG (max 10s, continue anyway if timeout)
                    try:
                        page.wait_for_selector(".mandala-svg", timeout=TIMEOUT_MANDALA_WAIT_MS)
                    except Exception as e:
                        if verbose:
                            print(f"   [Warning] Mandala SVG wait timed out after {TIMEOUT_MANDALA_WAIT_MS/1000}s ({e}). Continuing...")

                    # Wait for fonts (max 10s, continue anyway if timeout)
                    try:
                        page.wait_for_function("document.fonts.status === 'loaded'", timeout=TIMEOUT_FONTS_WAIT_MS)
                    except Exception as e:
                        if verbose:
                            print(f"   [Warning] Fonts wait timed out after {TIMEOUT_FONTS_WAIT_MS/1000}s ({e}). Continuing...")

                    page.wait_for_timeout(200)

                    # Ensure settled animation state
                    page.evaluate("if (window.certAnim) { window.certAnim.seek(8000); }")
                    page.screenshot(path=str(out_path), full_page=False)
                    browser.close()

            except Exception as ex:
                if verbose:
                    print(f"   [Fallback] Playwright render failed ({ex}), falling back to Pillow generator...")
                # Pure-Python Pillow Fallback
                from certificates.preview import generate_og_preview
                fallback_bytes = generate_og_preview(cert_data)
                import io
                img = Image.open(io.BytesIO(fallback_bytes)).convert("RGB")
                img = img.resize((1920, 1080), Image.Resampling.LANCZOS)
                img.save(str(out_path), "PNG")

        elapsed = time.monotonic() - start_time
        if elapsed > TIMEOUT_WHOLE_RENDER_SEC:
            raise TimeoutError(f"Render exceeded hard limit of {TIMEOUT_WHOLE_RENDER_SEC}s (took {elapsed:.1f}s)")

        return str(out_path)


def render_social_preview_png(cert_data: Dict[str, Any], force_rebuild: bool = False) -> str:
    """
    Generates a 1200x630 Open Graph social preview PNG.
    Crops/pads the 1920x1080 render to exact 1.905 aspect ratio on warm cream paper.
    """
    v_id = cert_data.get("id", "UNKNOWN")
    c_hash = compute_content_hash(cert_data)
    out_dir = get_export_dir(v_id)
    out_path = out_dir / f"cert_{v_id}_{c_hash}_1200x630.png"

    if out_path.exists() and not force_rebuild:
        return str(out_path)

    full_png = render_png_export(cert_data, force_rebuild=force_rebuild)

    with Image.open(full_png) as img:
        img_rgb = img.convert("RGB")
        target_w, target_h = 1200, 630
        scaled = img_rgb.resize((1200, 675), Image.Resampling.LANCZOS)
        top = (675 - 630) // 2
        cropped = scaled.crop((0, top, 1200, top + 630))
        cropped.save(str(out_path), "PNG", optimize=True)

    return str(out_path)


# ==============================================================================
# PDF RENDERING (16:9 HIGH-RES SINGLE PAGE)
# ==============================================================================

def render_pdf_export(cert_data: Dict[str, Any], force_rebuild: bool = False, verbose: bool = False) -> str:
    """
    Generates a 16:9 single-page PDF certificate from high-res PNG.
    """
    start_time = time.monotonic()
    v_id = cert_data.get("id", "UNKNOWN")
    c_hash = compute_content_hash(cert_data)
    out_dir = get_export_dir(v_id)
    out_path = out_dir / f"cert_{v_id}_{c_hash}.pdf"

    if out_path.exists() and not force_rebuild:
        if verbose:
            print(f"   [Cache Hit] Using existing PDF: {out_path.name}")
        return str(out_path)

    full_png = render_png_export(cert_data, force_rebuild=force_rebuild, verbose=verbose)

    id_lock = get_id_lock(v_id)
    with id_lock:
        if out_path.exists() and not force_rebuild:
            return str(out_path)

        with Image.open(full_png) as img:
            rgb_img = img.convert("RGB")
            rgb_img.save(str(out_path), "PDF", resolution=150.0)

        elapsed = time.monotonic() - start_time
        if elapsed > TIMEOUT_WHOLE_RENDER_SEC:
            raise TimeoutError(f"PDF render exceeded hard limit of {TIMEOUT_WHOLE_RENDER_SEC}s (took {elapsed:.1f}s)")

        return str(out_path)


# ==============================================================================
# VIDEO RENDERING (1280x720 ANIMATED MP4 < 3MB)
# ==============================================================================

def render_video_export(cert_data: Dict[str, Any], force_rebuild: bool = False, verbose: bool = True) -> Dict[str, Any]:
    """
    Renders deterministic frame-by-frame 1280x720 animated MP4 under 3 MB.
    Prints progress every 50 frames.
    """
    v_id = cert_data.get("id", "UNKNOWN")
    c_hash = compute_content_hash(cert_data)
    out_dir = get_export_dir(v_id)
    out_path = out_dir / f"cert_{v_id}_{c_hash}_720p.mp4"

    if out_path.exists() and not force_rebuild:
        size = out_path.stat().st_size
        if verbose:
            print(f"   [Cache Hit] Using existing MP4: {out_path.name} ({size / (1024*1024):.2f} MB)")
        return {
            "path": str(out_path),
            "size_bytes": size,
            "size_mb": round(size / (1024 * 1024), 2),
            "cached": True
        }

    id_lock = get_id_lock(v_id)
    with id_lock:
        if out_path.exists() and not force_rebuild:
            size = out_path.stat().st_size
            return {
                "path": str(out_path),
                "size_bytes": size,
                "size_mb": round(size / (1024 * 1024), 2),
                "cached": True
            }

        with RENDER_GLOBAL_LOCK:
            html = render_html_for_certificate(cert_data)
            meta = encode_certificate_video(
                html_content=html,
                output_path=str(out_path),
                fps=30,
                total_duration_s=12.6,
                initial_bitrate_k=1800,
                initial_width=1280,
                initial_height=720,
                verbose=verbose
            )
            meta["cached"] = False
            return meta
