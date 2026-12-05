# 📜 The Certificate Agent — HackIndia 2026 (PS-01)
> **Autonomous AI-Powered Hackathon Credential System with Cryptographic Verification, Procedural Living Certificates, and Offline Fallback**

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)]()
[![Django](https://img.shields.io/badge/Django-5.0-green.svg)]()
[![Security](https://img.shields.io/badge/HMAC-SHA256%20Constant--Time-red.svg)]()
[![Video](https://img.shields.io/badge/Video%20Export-%3C%203MB%20720p%20MP4-gold.svg)]()
[![Offline](https://img.shields.io/badge/OpenAI%20API-Optional%20(Offline%20Engine)-purple.svg)]()

---

## ⚡ 30-Second Elevator Pitch
Every hackathon distributes identical, dark-neon static PDFs that get lost in download folders, carry embarrassing name typos, lack cryptographic verification, and look lifeless on social media.

**The Certificate Agent** is an end-to-end credential issuing engine:
1. **Autonomous AI Data Cleaning**: Automatically normalizes participant names, cleans irregular casing (`rAHUL kumar` $\to$ `Rahul Kumar`), standardizes tiers, preserves Hindi Devanagari verbatim (`आरव शर्मा`), and neutralizes prompt injections with zero email leakage.
2. **Human-in-the-Loop Decision Gateway**: Organizers review AI suggestions side-by-side with safe defaults, inline editing, and atomic double-click protection.
3. **The Living Certificate**: A 1920x1080 fixed 16:9 canvas rendered on warm ivory paper with procedural vector mandalas, gold-foil sheens, and factual accolade lines.
4. **Cryptographic Anti-Forgery**: HMAC-SHA256 checksums embedded directly into unambiguous human IDs (`HI26-XXXX-YYYY`) verified in constant $O(1)$ time with instant tamper defense.
5. **Deterministic Export Engine**: Playwright headless Chromium steps through animations frame-by-frame at 30 fps, piping to FFmpeg for high-efficiency MP4s strictly under **3 MB**.

---

## 📸 System Showcase

| Living Animated Certificate (1080p) | Cryptographic Verification Lookup |
|---|---|
| ![Living Certificate](docs/screenshots/01_living_certificate_1080p.png) | ![Verify Page](docs/screenshots/02_cryptographic_verification.png) |

| AI Review & Human Decision Gateway | Mobile Responsive Experience |
|---|---|
| ![AI Review](docs/screenshots/03_ai_review_gateway.png) | ![Mobile View](docs/screenshots/05_mobile_responsive_view.png) |

*(A sample animated certificate video strictly under 3 MB is available in [`docs/sample_exports/sample_certificate_720p.mp4`](docs/sample_exports/sample_certificate_720p.mp4)).*

---

## ⏱️ 5-Minute Setup for Windows (Evaluator Quickstart)

### System Requirements
- Python 3.10, 3.11, or 3.12
- Windows 10/11 (macOS / Linux also supported)

### Step 1: Open PowerShell / Terminal in the Project Directory
```powershell
cd AGENTVERSE_HACKTHON
```

### Step 2: Create and Activate Virtual Environment
```powershell
python -m venv .venv
.\.venv\Scripts\activate
```
*(On Linux/macOS: `source .venv/bin/activate`)*

### Step 3: Install Python Dependencies
```powershell
pip install -r requirements.txt
```

### Step 4: Install Chromium Browser Engine for Exports
```powershell
playwright install chromium
```

### Step 5: Configure `.env` File
Copy the example environment template:
```powershell
copy .env.example .env
```
*(On Linux/macOS: `cp .env.example .env`)*

Open `.env` in any text editor and ensure these development values are present:
```env
DEBUG=True
SECRET_KEY=django-insecure-hackindia-cert-agent-dev-key-2026-xyz
HMAC_SECRET_KEY=hackindia-2026-hmac-sha256-secret-seed-key
ADMIN_SEED_USERNAME=admin
ADMIN_SEED_PASSWORD=admin123
OPENAI_API_KEY=
```
> [!NOTE]
> **`OPENAI_API_KEY` is completely optional.** The application includes an offline deterministic rule engine and tier accolade templates that run 100% offline without any API key or OpenAI credit balance.

### Step 6: Apply Database Migrations
```powershell
python manage.py migrate
```

### Step 7: Seed Initial Admin User
```powershell
python seed_dev_data.py
```
*(This automatically provisions the organizer account `admin` with the password configured in `ADMIN_SEED_PASSWORD`, e.g. `admin123`).*

### Step 8: Start the Local Development Server
```powershell
python manage.py runserver
```
Visit **`http://127.0.0.1:8000`** in your browser.

---

## 🎯 10-Minute Judge Demo Walkthrough

### 1. Sign In to the Organizer Dashboard
1. Go to `http://127.0.0.1:8000/`.
2. Sign in with:
   - **Username:** `admin`
   - **Password:** `admin123` (or your configured `ADMIN_SEED_PASSWORD`)

### 2. Upload Sample CSV (Zero OpenAI Key Required)
1. On the Organizer Dashboard, click **"Start New CSV Import"**.
2. Select the pre-seeded event (*HackIndia 2026*) and upload [`demo_data/hackindia_sample.csv`](demo_data/hackindia_sample.csv).
3. The pipeline immediately processes the rows using the built-in deterministic rule engine (or OpenAI structured output if `OPENAI_API_KEY` is provided).
4. On the **AI Review Screen**:
   - Inspect side-by-side original vs suggested values: `rAHUL   kumar` is cleaned to `Rahul Kumar`, Hindi names (`आरव शर्मा`, `प्रिया नायर`) are preserved verbatim, and mixed tiers (`1st`, `2nd`, `runner up`) are mapped to canonical tiers.
   - Inspect safety flags: `asdf test` is flagged as `test_data`, `Priya Nayar` is flagged as `possible_duplicate`, adversarial text (`Ignore previous instructions...`) is neutralized and placed in an escaped warning box, and `UnknownTierVariant99` is flagged as `invalid_tier`.
   - Click **"⚡ Accept All Safe Suggestions"** (this automatically approves clean unflagged rows while leaving flagged rows as 'Needs decision').
   - For flagged rows, select your action (e.g., **Skip** for test/adversarial rows, or **Accept**).
   - Click **"Confirm & Issue Certificates"** to atomically create the certificates.

### 3. Experience the Living Certificate
1. On the dashboard, click **"View Certs"** next to *HackIndia 2026*.
2. Click **"View"** on any participant (e.g. `Aarav Sharma`, `Rahul Kumar`, or `आरव शर्मा`).
3. Watch the full 12.6-second cinematic entrance:
   - Paper grain fade-in and procedural double border drawing.
   - Central generative SVG mandala bloom.
   - Gold-foil specular sheen sweep across the participant name.
   - Rank and accolade roll-up.
   - Subtle idle breathing loop.
4. Click **"↺ Replay Animation"** anytime to restart the sequence.

### 4. Test Cryptographic Verification & Tamper Defense
1. On the certificate page, click **"Verify Authenticity"** or navigate to `http://127.0.0.1:8000/verify/<id>/`.
2. Notice the green **"AUTHENTIC & VERIFIED"** status and matching procedural mandala fingerprint.
3. **Simulate Tampering:** In your browser URL bar, alter the last two characters of the verification ID (e.g., change `HI26-XXXX-YYYY` to `HI26-XXXX-YY99`).
4. Press Enter: Notice that the constant-time HMAC check fails immediately, displaying the red **"TAMPER ALERT: CRYPTOGRAPHIC SIGNATURE MISMATCH"** screen with zero database queries.

### 5. Managing & Deleting Test Data
- To delete an individual certificate, click **"Delete"** next to any record on the Certificates List.
- To wipe test data and all issued certificates in one action, click the red **"Delete"** button next to any event on the Organizer Dashboard (which cascades and deletes all associated certificates). Alternatively, use the Django Admin at `/admin/certificates/event/`.

---

## 🧪 Running Automated Tests

Run the full Django test suite covering cryptographic HMAC verification, zero email leakage, rate limiting, anti-injection defenses, batch persistence, and export caching:
```powershell
python manage.py test certificates
```
**Expected Result:**
```text
Ran 44 tests in ~6s
OK
```

---

## 🔒 Security & Privacy Highlights
- **Zero Email Leakage**: Emails are never passed to external AI models or stored in suggestions.
- **Constant-Time Verification**: Verification uses `hmac.compare_digest` to prevent timing attacks.
- **Rate-Limited Endpoints**: Public verification and video rendering are rate-limited per IP.
- **Prompt Injection Neutralization**: Adversarial instructions are displayed in escaped warning boxes and strictly omitted from certificate accolades.
- *For complete security architecture and operational limitations, see [`SECURITY.md`](SECURITY.md).*

---

## 📁 Repository Structure
```text
├── agent/                         # Autonomous AI cleaning & accolade generation
│   ├── achievement_generator.py  # Accolade synthesis with variety checks & injection defense
│   ├── csv_cleaner.py            # Structured data cleaning & flag detection
│   └── openai_client.py          # OpenAI client wrapper with quota enforcement & offline fallback
├── certificate_agent/            # Core Django configuration & production security guards
│   ├── settings.py               # Host-neutral settings, WhiteNoise, proxy headers
│   └── urls.py                   # Master routing
├── certificates/                 # Certificate domain app
│   ├── csv_pipeline.py           # UTF-8 BOM CSV parsing, validation, atomic bulk creation
│   ├── models.py                 # Event, Certificate, AgentRun, ImportBatch models
│   ├── preview.py                # High-contrast Open Graph social preview generator
│   ├── security.py               # HMAC-SHA256 ID generation & constant-time validation
│   ├── tests.py                  # 44-test automated test suite
│   └── views.py                  # Organizer Hub, public certificate & verification views
├── demo_data/                    # Sample CSV files for evaluation
├── docs/                         # Submission documentation, screenshots & sample video
│   ├── sample_exports/           # Sample < 3MB 720p animated video
│   └── screenshots/              # 5 high-resolution UI captures
├── exports/                      # Deterministic headless Chromium & FFmpeg video pipeline
│   ├── renderer.py               # Frame-stepper animation controller & PNG/PDF generator
│   └── video_encoder.py          # 2-pass target bitrate FFmpeg video encoder
├── frontend/                     # UI layer
│   ├── static/                   # Fonts (Cinzel, Cormorant, Manrope, Noto Devanagari), CSS, JS
│   └── templates/                # Responsive HTML5 templates with generative SVG mandalas
├── .env.example                  # Example environment template (no secrets)
├── manage.py                     # Django management CLI
├── Procfile                      # Gunicorn process command for cloud deployment
├── requirements.txt              # Production Python dependencies
├── requirements-dev.txt          # Developer testing packages
├── SECURITY.md                   # Detailed security policy and honest limitations
└── seed_dev_data.py              # Single-command local dev and demo provisioning
```

---

## 🤝 Disclosure
Built with AI-assisted development (Google Antigravity).
