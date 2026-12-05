"""
CSV parsing, validation, normalization, and bulk certificate generation engine.
Includes:
- UTF-8 with BOM support (Excel export & Hindi Devanagari compatibility)
- Case-insensitive tier normalization (e.g. "1st", "WINNER" -> "Winner")
- Duplicate detection (intra-file and against database)
- CSV / Excel Formula Injection defense (=, +, -, @ prefix sanitization)
- Idempotent bulk creation in a single atomic transaction
- Phase 6 AI cleaning pluggable hook stub
"""

import io
import csv
import re
from typing import List, Dict, Tuple, Any
from django.db import transaction
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from .models import Event, Certificate
from .security import generate_verification_id
from agent.achievement_generator import generate_achievement_line

# Canonical Tiers
CANONICAL_TIERS = {
    'winner': 'Winner',
    '1st': 'Winner',
    'first': 'Winner',
    'champion': 'Winner',
    'champions': 'Winner',
    'rank 1': 'Winner',
    '1': 'Winner',

    'runner-up': 'Runner-up',
    'runner up': 'Runner-up',
    'runnerup': 'Runner-up',
    '1st runner up': 'Runner-up',
    '1st runner-up': 'Runner-up',
    '2nd': 'Runner-up',
    'second': 'Runner-up',
    'rank 2': 'Runner-up',
    '2': 'Runner-up',
    'runner': 'Runner-up',

    'finalist': 'Finalist',
    'finalists': 'Finalist',
    'top 10': 'Finalist',
    'top 5': 'Finalist',
    'top 3': 'Finalist',
    'top 15': 'Finalist',
    'top 20': 'Finalist',
    'top ten': 'Finalist',
    'top': 'Finalist',
    '3rd': 'Finalist',
    'third': 'Finalist',
    'honorable mention': 'Finalist',
    'special mention': 'Finalist',

    'participant': 'Participant',
    'participation': 'Participant',
    'participated': 'Participant',
    'attendee': 'Participant',
    'attendees': 'Participant',
}


def normalize_tier(raw_tier: str) -> Tuple[str, bool]:
    """
    Normalizes a tier string case-insensitively.
    Returns (mapped_tier, is_valid).
    """
    if not raw_tier or not raw_tier.strip():
        return ('Participant', True)
    
    clean = re.sub(r'\s+', ' ', raw_tier.strip().lower())
    if clean in CANONICAL_TIERS:
        return (CANONICAL_TIERS[clean], True)

    # Support variants like "top 10", "top 12", "top 10 finalist"
    if re.match(r'^top\s+\d+(\s+finalists?)?$', clean):
        return ('Finalist', True)
    
    # Capitalized direct match fallback
    cap = raw_tier.strip().capitalize()
    if cap in ['Winner', 'Runner-up', 'Finalist', 'Participant']:
        return (cap, True)

    return (raw_tier.strip(), False)


def sanitize_csv_field(val: Any) -> str:
    """
    Neutralizes CSV / Spreadsheet formula injection:
    Prepends a single quote if the field begins with =, +, -, @, or tab/CR.
    """
    if val is None:
        return ""
    s = str(val)
    if not s:
        return ""
    if s[0] in ('=', '+', '-', '@', '\t', '\r') or (s.lstrip() and s.lstrip()[0] in ('=', '+', '-', '@')):
        return f"'{s.strip()}"
    return s.strip()


def clean_csv_with_ai(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Pluggable extension hook where the Phase 6 AI agent connects.
    Currently returns rows as-is.
    """
    return rows


def parse_and_validate_csv(file_obj, event: Event) -> Dict[str, Any]:
    """
    Validates uploaded CSV file for an event:
    - Maximum 2 MB size check
    - Max 1000 rows
    - Decodes with utf-8-sig (handles Excel UTF-8 BOM & Hindi characters)
    - Validates name (required, max 80 chars), email format, tier, rank
    - Checks duplicate within file and against event's existing certificates in DB
    """
    # 1. Size guard (max 2 MB)
    if hasattr(file_obj, 'size') and file_obj.size > 2 * 1024 * 1024:
        raise ValueError("File size exceeds 2 MB limit.")

    content = file_obj.read()
    if isinstance(content, bytes):
        content = content.decode('utf-8-sig', errors='replace')

    csv_reader = csv.DictReader(io.StringIO(content))
    if not csv_reader.fieldnames:
        raise ValueError("The uploaded CSV file is empty or missing headers.")

    # Normalize header column names
    field_map = {}
    for h in csv_reader.fieldnames:
        if not h: continue
        clean_h = h.strip().lower()
        if 'name' in clean_h and 'project' not in clean_h and 'event' not in clean_h:
            field_map['name'] = h
        elif 'email' in clean_h or 'mail' in clean_h:
            field_map['email'] = h
        elif 'tier' in clean_h or 'category' in clean_h:
            field_map['tier'] = h
        elif 'rank' in clean_h or 'position' in clean_h:
            field_map['rank'] = h
        elif 'project' in clean_h or 'team' in clean_h:
            field_map['project'] = h

    if 'name' not in field_map:
        raise ValueError("CSV must contain a 'name' column.")

    # Pre-fetch existing participant signatures in DB for this event to detect duplicate lookups in O(1)
    existing_db_records = set(
        Certificate.objects.filter(event=event).values_list('participant_name', 'tier')
    )
    existing_db_emails = set(
        Certificate.objects.filter(event=event).exclude(email='').values_list('email', flat=True)
    )

    seen_in_file_names = {}
    seen_in_file_emails = {}

    preview_rows = []
    error_count = 0
    warning_count = 0
    valid_count = 0

    row_idx = 1
    for raw_row in csv_reader:
        if row_idx > 1000:
            break

        name_val = raw_row.get(field_map.get('name', 'name'), '').strip()
        email_val = raw_row.get(field_map.get('email', 'email'), '').strip()
        tier_val = raw_row.get(field_map.get('tier', 'tier'), '').strip()
        rank_val = raw_row.get(field_map.get('rank', 'rank'), '').strip()
        project_val = raw_row.get(field_map.get('project', 'project'), '').strip()

        # Skip completely empty rows
        if not name_val and not tier_val and not email_val:
            continue

        reasons = []
        status = "OK"
        email_invalid = False
        rank_invalid = False
        name_too_long = False
        tier_invalid = False
        duplicate_pair = False
        email_duplicate = False

        # 1. Validate Name
        if not name_val:
            status = "Error"
            reasons.append("Participant name is required.")
        elif len(name_val) > 80:
            status = "Error"
            name_too_long = True
            reasons.append("Name exceeds maximum 80 characters.")

        # 2. Normalize and Validate Tier
        mapped_tier, is_tier_valid = normalize_tier(tier_val)
        if not is_tier_valid:
            status = "Error"
            tier_invalid = True
            reasons.append(f"Unrecognized tier '{tier_val}'. Must be Winner, Runner-up, Finalist, or Participant.")

        # 3. Validate Rank
        rank_int = None
        if rank_val:
            try:
                rank_int = int(rank_val)
                if rank_int <= 0:
                    status = "Error"
                    rank_invalid = True
                    reasons.append("Rank must be a positive integer.")
            except ValueError:
                status = "Error"
                rank_invalid = True
                reasons.append(f"Invalid rank '{rank_val}'. Must be an integer.")

        # 4. Validate Email Format (optional)
        if email_val:
            try:
                validate_email(email_val)
            except ValidationError:
                status = "Warning" if status != "Error" else "Error"
                email_invalid = True
                reasons.append(f"Invalid email format '{email_val}'.")

        # 5. Duplicate Checks
        # A. Duplicate within file (flag BOTH rows of the duplicate pair)
        norm_name_key = re.sub(r'\s+', ' ', name_val).strip().lower()
        name_tier_key = (norm_name_key, mapped_tier.lower())
        if name_tier_key in seen_in_file_names:
            status = "Error"
            duplicate_pair = True
            first_idx = seen_in_file_names[name_tier_key]
            preview_rows[first_idx]['duplicate_pair'] = True
            reasons.append("Duplicate row in CSV file (same name & tier).")
        else:
            seen_in_file_names[name_tier_key] = len(preview_rows)

        if email_val:
            email_lower = email_val.lower()
            if email_lower in seen_in_file_emails:
                email_duplicate = True
                first_e_idx = seen_in_file_emails[email_lower]
                preview_rows[first_e_idx]['email_duplicate'] = True
                if status != "Error":
                    status = "Warning"
                    reasons.append("Duplicate email within CSV file.")
            else:
                seen_in_file_emails[email_lower] = len(preview_rows)

        # B. Duplicate against database for this event
        if (name_val, mapped_tier) in existing_db_records:
            status = "Warning" if status != "Error" else "Error"
            reasons.append("Certificate already exists in database for this event.")
        if email_val and email_val.lower() in {e.lower() for e in existing_db_emails}:
            if status == "OK":
                status = "Warning"
                reasons.append("Participant email already has a certificate in this event.")

        if status == "Error":
            error_count += 1
        elif status == "Warning":
            warning_count += 1
        else:
            valid_count += 1

        preview_rows.append({
            'row_idx': row_idx,
            'name': name_val,
            'email': email_val,
            'raw_tier': tier_val or 'Participant',
            'mapped_tier': mapped_tier,
            'rank': rank_int,
            'project': project_val,
            'status': status,
            'reason': "; ".join(reasons) if reasons else "Ready to issue",
            'is_valid': status != "Error",
            'email_invalid': email_invalid,
            'rank_invalid': rank_invalid,
            'name_too_long': name_too_long,
            'tier_invalid': tier_invalid,
            'duplicate_pair': duplicate_pair,
            'email_duplicate': email_duplicate,
        })
        row_idx += 1

    # Run through AI hook (for Phase 6)
    preview_rows = clean_csv_with_ai(preview_rows)

    return {
        'rows': preview_rows,
        'total_rows': len(preview_rows),
        'valid_count': valid_count,
        'warning_count': warning_count,
        'error_count': error_count,
        'can_proceed': error_count == 0 and len(preview_rows) > 0,
    }


def bulk_create_certificates(event: Event, rows_data: List[Dict[str, Any]]) -> Dict[str, int]:
    """
    Idempotent bulk generation in a single database transaction.
    Checks existing certificates in this event to avoid duplicates.
    Chunks inserts for performance.
    """
    created_count = 0
    skipped_count = 0
    error_count = 0

    # Fetch existing records in event to guarantee idempotency
    existing_records = set(
        Certificate.objects.filter(event=event).values_list('participant_name', 'tier')
    )

    certs_to_create = []

    from agent.achievement_generator import generate_achievement_line, generate_achievement_lines_batch

    with transaction.atomic():
        rows_to_process = []
        for row in rows_data:
            name = row.get('name', '').strip()
            mapped_tier = row.get('mapped_tier', 'Participant')
            email = row.get('email', '').strip()
            rank = row.get('rank')
            project = row.get('project', '').strip()

            if not name:
                error_count += 1
                continue

            # Idempotency check: skip already created certificates
            if (name, mapped_tier) in existing_records:
                skipped_count += 1
                continue

            rows_to_process.append({
                'name': name,
                'tier': mapped_tier,
                'email': email,
                'rank': rank if isinstance(rank, int) else None,
                'project': project,
                'has_prompt_injection': row.get('has_prompt_injection', False),
            })
            existing_records.add((name, mapped_tier))

        # Generate achievement lines with batch-level variety check
        batch_items = [
            {
                'tier': r['tier'],
                'rank': r['rank'],
                'project': r['project'],
                'has_prompt_injection': r['has_prompt_injection']
            }
            for r in rows_to_process
        ]
        generated_lines = generate_achievement_lines_batch(batch_items)

        for r, (line, is_ai) in zip(rows_to_process, generated_lines):
            unique_id = generate_verification_id(prefix="HI26")
            while Certificate.objects.filter(verification_id=unique_id).exists():
                unique_id = generate_verification_id(prefix="HI26")

            cert = Certificate(
                event=event,
                verification_id=unique_id,
                participant_name=r['name'],
                email=r['email'],
                tier=r['tier'],
                rank=r['rank'],
                project_name=r['project'],
                ai_accolade=line,
                achievement_line=line,
                ai_generated=is_ai,
            )
            certs_to_create.append(cert)

        # Bulk insert in chunks of 100
        if certs_to_create:
            Certificate.objects.bulk_create(certs_to_create, batch_size=100)
            created_count = len(certs_to_create)

    return {
        'created': created_count,
        'skipped': skipped_count,
        'errors': error_count,
        'total_processed': len(rows_data),
    }


def export_errors_csv(error_rows: List[Dict[str, Any]]) -> str:
    """Exports rejected / error rows into a clean downloadable CSV with error reasons."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Row', 'Name', 'Email', 'Tier', 'Rank', 'Project', 'Error Reason'])
    for r in error_rows:
        writer.writerow([
            r.get('row_idx', ''),
            sanitize_csv_field(r.get('name', '')),
            sanitize_csv_field(r.get('email', '')),
            sanitize_csv_field(r.get('raw_tier', '')),
            r.get('rank', ''),
            sanitize_csv_field(r.get('project', '')),
            sanitize_csv_field(r.get('reason', '')),
        ])
    return output.getvalue()


def export_links_csv(certificates: List[Certificate], base_url: str) -> str:
    """
    Exports issued certificates with sanitized formula injection protection.
    Columns: name, tier, rank, id, public_url, verify_url
    """
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Name', 'Tier', 'Rank', 'Verification ID', 'Public Certificate URL', 'Public Verification URL'])
    
    clean_base = base_url.rstrip('/')
    for c in certificates:
        pub_url = f"{clean_base}/c/{c.verification_id}/"
        ver_url = f"{clean_base}/verify/{c.verification_id}/"
        writer.writerow([
            sanitize_csv_field(c.participant_name),
            sanitize_csv_field(c.tier),
            c.rank or '',
            sanitize_csv_field(c.verification_id),
            sanitize_csv_field(pub_url),
            sanitize_csv_field(ver_url),
        ])
    return output.getvalue()
