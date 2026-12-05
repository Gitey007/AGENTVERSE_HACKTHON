# 🛡️ Security Policy & Architecture

**Project:** The Certificate Agent (HackIndia PS-01)  
**Status:** HackIndia 2026 Submission Ready

---

## 1. Security Architecture & Protections

### A. Cryptographic Anti-Forgery (HMAC-SHA256)
- Every certificate ID (`HI26-XXXX-YYYY`) embeds a deterministic, truncated HMAC-SHA256 checksum calculated from the event prefix, random payload, and secret `HMAC_SECRET_KEY`.
- Checksums are encoded in an unambiguous 32-character alphabet (`23456789ABCDEFGHJKLMNPQRSTUVWXYZ`) that eliminates visually confusable glyphs (`0`/`O`, `1`/`I`).
- Verification is performed in $O(1)$ constant time using `hmac.compare_digest` **before** any database query is issued. Forged, manipulated, or tampered IDs are rejected at the edge with zero database load.

### B. Zero Email Leakage Guarantee
- Participant email addresses are strictly isolated in `parsed_rows` solely for local certificate issuance and owner administration.
- Code-side serialization filters strip email fields prior to any AI cleaning or accolade generation payload.
- Emails are **never** passed to OpenAI models, **never** stored in `ImportBatch.ai_suggestions`, **never** logged in `AgentRun.changes_log`, and **never** exposed on public endpoints (`/c/<id>/` or `/verify/<id>/`).

### C. Per-IP Rate Limiting Defense
- Rate limiting is enforced via a client-IP cache tracker supporting trusted reverse proxies (`X-Forwarded-For` verified only when `TRUST_PROXY=1`).
- **Verification Endpoint** (`/verify/`): Capped at **120 requests/minute per IP** to prevent automated ID enumeration attacks.
- **Export & Video Endpoints** (`/c/<id>/download/mp4/`): Strict rendering cap of **5 renders per hour per IP** to safeguard server CPU and memory against denial-of-service attempts.

### D. Real-Time Revocation Enforcement
- Organizers can toggle certificate revocation status instantly from the dashboard with an audited reason.
- Revoked certificates are flagged immediately on public lookup pages (`/verify/<id>/`) with a prominent red badge.
- Download endpoints (`/download/png/`, `/download/pdf/`, `/download/mp4/`) immediately block file serving for revoked certificates.

### E. Prompt Injection Resistance & Data Sanitization
- Untrusted user input from uploaded CSVs is isolated in strict delimiters (`<<<DATA>>>`).
- Code-level checks scan for adversarial prompt injection phrases (`ignore previous`, `system override`, `something rude`).
- Neutralized injection attempts are flagged as `prompt_injection_attempt`, rendered inside an escaped warning code box in the human review UI, and **strictly omitted** from certificate accolades.
- CSV exports apply formula injection sanitization to neutralize Excel command execution vulnerabilities (`=`, `+`, `-`, `@`).

### F. Idempotent Import Batches & Atomic Locks
- CSV imports and human decisions are persisted in the `ImportBatch` database model (surviving server restarts and valid for 24 hours).
- Certificate generation uses atomic transactions with row-level locks (`select_for_update()`). Duplicate submissions or double-clicks on the Confirm button are rejected cleanly, preventing duplicate certificate creation.

---

## 2. Honest Known Limitations

To ensure transparency for hackathon evaluators, please note the following operational constraints:

1. **QR Code URL Binding (`SITE_URL`)**:
   - The QR code on each certificate encodes `f"{SITE_URL}/verify/{id}/"`.
   - In a local evaluation environment (`http://127.0.0.1:8000`), scanning the QR code with an external smartphone will not resolve unless both devices share a local network (e.g. `http://192.168.x.x:8000`) or the application is hosted publicly on HTTPS.

2. **Single-Worker Render Concurrency**:
   - On-demand video rendering uses Playwright Chromium and FFmpeg with process-level locking (`RENDER_GLOBAL_LOCK`).
   - If deployed on a multi-core server with live rendering enabled (`RENDER_ENABLED=1`), a single worker process or a dedicated background task worker should be used to prevent GPU/CPU thrashing. (For low-memory hosts, our hybrid pre-rendered bundle delivery with `RENDER_ENABLED=0` is recommended).

3. **HMAC Key Immutability**:
   - The `HMAC_SECRET_KEY` is mathematically bound to issued IDs. Changing `HMAC_SECRET_KEY` after issuing certificates will cause previously issued IDs to fail verification. Set your production `HMAC_SECRET_KEY` once before live issuance.

4. **Rate Limiting Behind Proxies**:
   - Behind reverse proxies (e.g. Cloudflare, Render, AWS ALB), `TRUST_PROXY=1` must be set in `.env` so the app reads `X-Forwarded-For`. If `TRUST_PROXY=0`, all requests appear from the internal proxy IP.
