"""
Static preview card generator (1200x630) using Pillow for Open Graph & LinkedIn cards.
Provides an instant, zero-dependency preview image before Phase 5 headless exporter.
"""

import io
import math
from PIL import Image, ImageDraw, ImageFont
from django.conf import settings
from .security import get_mandala_seed


def generate_og_preview(cert) -> bytes:
    """
    Renders a 1200x630 social preview card for Open Graph / Twitter Cards.
    Deterministic layout using brand colors, paper texture, and vector mandala rosette.
    """
    width = 1200
    height = 630

    # 1. Warm Ivory Base Canvas
    img = Image.new("RGB", (width, height), color="#FBF6EA")
    draw = ImageDraw.Draw(img)

    # 2. Gradient Paper Simulation
    for y in range(height):
        ratio = y / height
        r = int(251 - ratio * 8)
        g = int(246 - ratio * 12)
        b = int(234 - ratio * 23)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # 3. Double Gold Border
    gold_color = (201, 162, 39)
    inner_border_color = (216, 199, 165)
    draw.rectangle([24, 24, width - 24, height - 24], outline=gold_color, width=3)
    draw.rectangle([34, 34, width - 34, height - 34], outline=inner_border_color, width=1)

    # 4. Corner Ornaments
    corner_len = 24
    for cx, cy in [(24, 24), (width - 24, 24), (24, height - 24), (width - 24, height - 24)]:
        dx = corner_len if cx == 24 else -corner_len
        dy = corner_len if cy == 24 else -corner_len
        draw.line([(cx, cy), (cx + dx, cy)], fill=gold_color, width=4)
        draw.line([(cx, cy), (cx, cy + dy)], fill=gold_color, width=4)

    # 5. Load standard fonts or default fallback
    font_large = None
    font_medium = None
    font_small = None
    font_kicker = None
    
    font_paths = [
        "C:\\Windows\\Fonts\\georgia.ttf",
        "C:\\Windows\\Fonts\\times.ttf",
        "C:\\Windows\\Fonts\\arial.ttf",
    ]
    for fp in font_paths:
        try:
            font_large = ImageFont.truetype(fp, size=52)
            font_medium = ImageFont.truetype(fp, size=28)
            font_small = ImageFont.truetype(fp, size=18)
            font_kicker = ImageFont.truetype(fp, size=20)
            break
        except Exception:
            continue

    if not font_large:
        font_large = font_medium = font_small = font_kicker = ImageFont.load_default()

    # 6. Left Typography Content
    ink_black = (43, 33, 24)
    brand_orange = (244, 123, 32)
    brand_green = (27, 138, 62)
    ink_muted = (93, 82, 69)

    # Brand Kicker Badge
    draw.rectangle([70, 60, 210, 95], fill=brand_orange)
    draw.text((82, 67), "HACKINDIA", fill=(255, 255, 255), font=font_kicker)
    draw.text((225, 68), "NATIONAL FLAGSHIP 2026", fill=brand_green, font=font_kicker)

    # Presents
    draw.text((70, 125), "CERTIFICATE OF ACHIEVEMENT PROUDLY PRESENTED TO", fill=ink_muted, font=font_small)

    # Participant Name
    participant_name = cert.participant_name or "Participant"
    if len(participant_name) > 30:
        participant_name = participant_name[:28] + "..."
    draw.text((70, 160), participant_name, fill=ink_black, font=font_large)

    # Gold Underline
    draw.line([(70, 235), (320, 235)], fill=gold_color, width=3)

    # Tier & Rank Highlight
    tier_text = f"TITLE: {cert.tier.upper()}"
    if cert.rank:
        tier_text += f" (RANK #{cert.rank})"
    draw.text((70, 260), tier_text, fill=brand_orange if cert.tier == "Winner" else brand_green, font=font_medium)

    # Project line
    if cert.project_name:
        draw.text((70, 310), f"Project: {cert.project_name}", fill=ink_muted, font=font_small)

    # Accolade / Event Meta
    event_name = cert.event.name if cert.event else "HackIndia 2026"
    organizer = cert.event.organizer_name if cert.event else "HackIndia Foundation"
    date_str = cert.event.date.strftime("%B %d, %Y") if cert.event and cert.event.date else "November 2026"
    draw.text((70, 360), f"Event: {event_name} · Organized by {organizer}", fill=ink_muted, font=font_small)
    draw.text((70, 395), f"Conferment Date: {date_str}", fill=ink_muted, font=font_small)

    # Revocation Alert on Preview if revoked
    if cert.is_revoked:
        draw.rectangle([70, 440, 520, 490], fill=(211, 47, 47))
        draw.text((85, 452), "⚠️ THIS CERTIFICATE HAS BEEN REVOKED", fill=(255, 255, 255), font=font_medium)

    # Verification ID Footer
    draw.rectangle([70, 520, 420, 565], fill=(255, 255, 255), outline=inner_border_color)
    draw.text((85, 532), f"VERIFICATION ID: {cert.verification_id}", fill=ink_black, font=font_small)

    # 7. Right Side: Deterministic Geometric Mandala
    seed_hex = get_mandala_seed(cert.verification_id)
    # Parse seed chunks for deterministic petals & angles
    seed_int = int(seed_hex[:8], 16)
    petals = 8 + (seed_int % 9) * 2  # 8, 10, 12, 14, 16, etc.
    
    center_x = 930
    center_y = 315
    max_r = 190

    # Draw concentric ornamental rings
    for r in [50, 90, 130, 170, max_r]:
        draw.ellipse([center_x - r, center_y - r, center_x + r, center_y + r], outline=(226, 215, 195), width=1)

    # Draw geometric petal spokes
    for i in range(petals):
        angle = (2 * math.pi / petals) * i
        px = center_x + max_r * math.cos(angle)
        py = center_y + max_r * math.sin(angle)
        draw.line([(center_x, center_y), (px, py)], fill=gold_color if i % 2 == 0 else brand_green, width=2)
        
        # Petal tips
        tip_r = max_r * 0.85
        ctrl_angle1 = angle - 0.12
        ctrl_angle2 = angle + 0.12
        p1 = (center_x + tip_r * math.cos(ctrl_angle1), center_y + tip_r * math.sin(ctrl_angle1))
        p2 = (center_x + tip_r * math.cos(ctrl_angle2), center_y + tip_r * math.sin(ctrl_angle2))
        draw.polygon([(px, py), p1, p2], outline=brand_orange, fill=None)

    # Center Rosette
    draw.ellipse([center_x - 30, center_y - 30, center_x + 30, center_y + 30], fill=gold_color, outline=ink_black, width=2)
    draw.ellipse([center_x - 12, center_y - 12, center_x + 12, center_y + 12], fill=(255, 255, 255))

    # Stamp Seal Badge (Overlapping lower-left of mandala)
    seal_x = 800
    seal_y = 440
    seal_r = 75
    draw.ellipse([seal_x - seal_r, seal_y - seal_r, seal_x + seal_r, seal_y + seal_r], fill=gold_color, outline=(153, 110, 6), width=3)
    draw.ellipse([seal_x - seal_r + 8, seal_y - seal_r + 8, seal_x + seal_r - 8, seal_y + seal_r - 8], outline=(255, 255, 255), width=2)
    draw.text((seal_x - 48, seal_y - 20), "HACKINDIA", fill=(59, 42, 2), font=font_small)
    draw.text((seal_x - 40, seal_y + 4), "VERIFIED", fill=(59, 42, 2), font=font_small)

    # Save to buffer
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
