"""
Security and cryptographic helpers:
1. Tamper-proof certificate verification IDs using HMAC-SHA256 (HI26-XXXX-YYYY).
   Unambiguous alphabet: excludes confusing characters (0, O, 1, I).
2. Deterministic SHA-256 seed generation for the vector mandala generator.
3. Offline high-contrast QR code data-URI generator with level M error correction.
4. Lightweight per-IP rate-limiter for public verification endpoints.
"""

import hmac
import hashlib
import secrets
import io
import base64
import qrcode
from PIL import Image
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured

# Unambiguous alphabet: 32 uppercase characters excluding 0, O, 1, I
UNAMBIGUOUS_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def get_hmac_secret() -> bytes:
    """Returns the HMAC secret key configured in settings. Enforces non-empty secret in production."""
    secret = getattr(settings, 'HMAC_SECRET_KEY', '')
    if not secret:
        if not getattr(settings, 'DEBUG', True):
            raise ImproperlyConfigured("HMAC_SECRET_KEY must be set in .env for production deployment.")
    return secret.encode('utf-8')


def compute_checksum(payload: str, length: int = 4, alphabet: str = UNAMBIGUOUS_ALPHABET) -> str:
    """
    Computes a truncated uppercase HMAC-SHA256 checksum mapped to the unambiguous alphabet.
    """
    secret = get_hmac_secret()
    digest = hmac.new(secret, payload.encode('utf-8'), hashlib.sha256).digest()
    return "".join(alphabet[b % len(alphabet)] for b in digest[:length])


def compute_legacy_hex_checksum(payload: str, length: int = 4) -> str:
    """Fallback checksum for legacy hex IDs created during initial setup."""
    secret = get_hmac_secret()
    digest = hmac.new(secret, payload.encode('utf-8'), hashlib.sha256).hexdigest()
    return digest[:length].upper()


def generate_verification_id(prefix: str = "HI26", payload_len: int = 4, checksum_len: int = 4) -> str:
    """
    Generates an easy-to-read, phonetic verification ID avoiding confusing characters:
    e.g. 'HI26-7AK9-E4PW'
    """
    entropy = "".join(secrets.choice(UNAMBIGUOUS_ALPHABET) for _ in range(payload_len))
    prefix_clean = prefix.strip().upper()
    body = f"{prefix_clean}-{entropy}"
    checksum = compute_checksum(body, length=checksum_len)
    return f"{body}-{checksum}"


def verify_id_hmac(verification_id: str, checksum_len: int = 4) -> bool:
    """
    Fast tamper-proof check. Returns True if ID matches expected HMAC checksum.
    Instantly rejects forged IDs before database queries using constant-time comparison.
    Supports both unambiguous alphabet and legacy hex checksums for backward compatibility.
    """
    if not verification_id or not isinstance(verification_id, str):
        return False
    
    parts = verification_id.strip().upper().split('-')
    if len(parts) < 3:
        return False
    
    checksum = parts[-1]
    body = "-".join(parts[:-1])
    
    # 1. Check primary unambiguous alphabet checksum
    expected = compute_checksum(body, length=checksum_len)
    if hmac.compare_digest(checksum, expected):
        return True

    # 2. Check legacy hex checksum (for backwards compatibility with Phase 0 seed IDs)
    legacy_expected = compute_legacy_hex_checksum(body, length=checksum_len)
    return hmac.compare_digest(checksum, legacy_expected)


def get_mandala_seed(verification_id: str) -> str:
    """
    Computes standard SHA-256 hex digest of the verification ID on the server.
    Ensures deterministic, HTTPS-independent seed generation for the client.
    """
    clean_id = (verification_id or "HI26-DEFAULT-0000").strip().upper()
    return hashlib.sha256(clean_id.encode('utf-8')).hexdigest()


def generate_qr_pil_image(url: str) -> Image.Image:
    """Generates PIL Image QR code with Level M error correction and proper quiet zone."""
    qr = qrcode.QRCode(
        version=None, # Auto-detect optimal matrix size
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4, # Standard 4-module quiet zone
    )
    qr.add_data(url)
    qr.make(fit=True)
    return qr.make_image(fill_color="#1A1815", back_color="#FFFFFF").convert("RGB")


def generate_qr_data_uri(url: str) -> str:
    """
    Generates a high-contrast black-and-white QR code as an inline base64 data-URI.
    Completely self-contained; requires zero external requests.
    """
    img = generate_qr_pil_image(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    return f"data:image/png;base64,{b64}"


def get_client_ip(request) -> str:
    """
    Safely retrieves the real client IP.
    Only trusts X-Forwarded-For if TRUST_PROXY is explicitly enabled in settings.
    """
    if getattr(settings, 'TRUST_PROXY', False):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '127.0.0.1')


def is_rate_limited(client_ip: str, max_requests: int = 120, window_seconds: int = 60) -> bool:
    """
    Lightweight, memory-efficient per-IP rate limiter using Django cache.
    Default: max 120 requests/minute per client IP.
    """
    if not client_ip:
        return False
    cache_key = f"rl_verify_{client_ip}"
    try:
        count = cache.get(cache_key, 0)
        if count >= max_requests:
            return True
        cache.set(cache_key, count + 1, timeout=window_seconds)
    except Exception:
        # Fail open if cache is unavailable so service never crashes
        return False
    return False
