# 🎬 The Certificate Agent — 4-Minute Live Demo Script
> **HackIndia 2026 Presentation Guide**  
> *Target Duration: 4 minutes (240 seconds)*

---

## ⏱️ Timeline & Script Outline

| Time | Segment | What to Show on Screen | Key Talking Points | Stage Fallback (If Something Fails) |
|---|---|---|---|---|
| **0:00 - 0:30** | **The Problem** | Open a generic dark neon hackathon certificate PDF / slide | *"Every hackathon gives out the same generic, dark-neon static PDF. They get forgotten in download folders, have typos in names, cannot be verified, and look terrible on LinkedIn."* | If projector fails, hold up phone displaying `/c/<id>/`. |
| **0:30 - 1:15** | **Upload Messy CSV & AI Agent Run** | Log in as Organizer $\to$ Click *"Start New CSV Import"* $\to$ Upload `demo_data/hackindia_sample.csv` $\to$ Watch Agent Run timeline cards light up. | *"Our autonomous agent cleans bad casing (`rAHUL   kumar` $\to$ `Rahul Kumar`), normalizes tiers (`1st` $\to$ `Winner`), preserves Hindi Devanagari verbatim (`आरव शर्मा`), and flags suspicious test data (`asdf test`) without ever leaking emails."* | **OFFLINE RULE ENGINE**: If WiFi/OpenAI is down, the built-in deterministic rule engine handles cleaning and safety flags completely offline with 0 external API calls. |
| **1:15 - 1:45** | **Human-in-the-Loop Review Gateway** | Show the AI Review Screen (`/dashboard/ai-review/<id>/`). Point out highlighted flags and click *"Accept All Safe Suggestions"*. | *"AI doesn't make unreviewed decisions. The organizer has full control: side-by-side comparisons, one-click safe approvals, and inline editing for edge cases."* | If browser locks, refresh `/dashboard/` and click the pending Agent Run. |
| **1:45 - 2:30** | **The Living Certificate & Animation** | Open Rahul Kumar's certificate (`/c/<id>/`). Let the 12-second animation play: paper fade, double border draw, central mandala unfold, gold-foil name reveal, rank roll-up, and idle breathing. | *"Behold a museum-grade light-themed certificate. Warm ivory paper, fractal grain, procedural vector mandala, and factual AI achievement lines without fake praise."* | Click **"↺ Replay Animation"** button or append `?autoplay=1` to force re-animation. |
| **2:30 - 3:00** | **Mobile Responsiveness & Phone QR Scan** | Show phone screen or shrink desktop browser to 390px (iPhone) / 360px (Android). Scan QR code on certificate with phone camera. | *"Notice: zero horizontal scroll, thumb-reachable buttons, and crystal-clear high-contrast QR code that scans instantly from any mobile device."* | Use the pre-saved mobile screenshot in `proof_c_cert_ai_line.png` or pre-load `/c/<id>/` on phone tab. |
| **3:00 - 3:30** | **Cryptographic Verification & Tamper Defense** | Land on `/verify/<id>/`. Show the matching visual mandala fingerprint and green "AUTHENTIC & VERIFIED" badge. Then change the last two characters in the URL (`HI26-...-99`). | *"Our HMAC-SHA256 signature is embedded directly in the ID. If an adversary tampers with a single character, it's rejected instantly with zero database queries."* | Open `/verify/HI26-BAD0-0000/` which is pre-configured to show the Red Tamper Alert state. |
| **3:30 - 4:00** | **LinkedIn Sharing & < 3MB Video Export** | Click *"Copy LinkedIn Post Caption"*, click *"Download MP4 (Animated)"*, show downloaded video playing smoothly. | *"Participants can add credentials to LinkedIn with one click and share a buttery-smooth 720p animated video strictly under 3 MB."* | If local video rendering takes more than 10 seconds, download the pre-rendered cached MP4 already bundled in `media/exports/`. |

---

## 🛡️ Presentation Safety Net Checklist
Before going on stage, perform these 3 checks:
1. **Local Server Running**: Ensure `python manage.py runserver` is active in a terminal.
2. **Demo Bundle Pre-Loaded**: Run `python manage.py import_demo_bundle` to ensure all 15 sample participants and pre-rendered MP4/PNG exports are ready on disk.
3. **Emergency Offline Mode**: If venue internet drops completely, the entire demo runs **100% offline**:
   - Deterministic procedural SVG mandalas generate locally via `mandala.js`.
   - Fonts are pre-cached locally in `frontend/static/fonts/`.
   - The CSV import pipeline runs completely offline with the deterministic fallback rule engine when no OpenAI key is set.
