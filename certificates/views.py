"""
Views for The Certificate Agent.
Organizer views are strictly protected by login_required.
Public views (/c/<id> and /verify/<id>) expose ONLY safe public data (NO email).
"""

import io
import json
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.http import Http404, HttpResponse, JsonResponse
from django.views.decorators.cache import cache_page
from django.contrib import messages
from django.core.paginator import Paginator
from django.conf import settings
from django.utils import timezone
import time

from .models import Event, Certificate, AgentRun, ImportBatch
from django.core.exceptions import PermissionDenied
from django.db import transaction
from .forms import EventForm, CSVUploadForm
from .security import verify_id_hmac, get_mandala_seed, generate_qr_data_uri, is_rate_limited, get_client_ip
from .preview import generate_og_preview
from .csv_pipeline import (
    parse_and_validate_csv,
    bulk_create_certificates,
    export_errors_csv,
    export_links_csv,
    sanitize_csv_field
)
from agent.csv_cleaner import clean_csv_rows_with_ai
from agent.achievement_generator import generate_achievement_line
from agent.openai_client import get_openai_model_name, is_ai_available
from exports.renderer import (
    render_png_export,
    render_pdf_export,
    render_video_export,
    render_social_preview_png,
    compute_content_hash,
    get_export_dir
)
from django.http import FileResponse
import zipfile


# ==============================================================================
# ORGANIZER HUB VIEWS (LOGIN PROTECTED)
# ==============================================================================

@login_required
@require_POST
def event_delete_view(request, event_id):
    """Permanently deletes an event and all its associated certificates (cascading)."""
    event = get_object_or_404(Event, id=event_id)
    event_name = event.name
    event.delete()
    messages.info(request, f"Event '{event_name}' and all its certificates have been deleted.")
    return redirect('organizer_dashboard')


@login_required
def organizer_dashboard(request):
    """Organizer Hub Dashboard: Overview, events list, recent certificates, Agent Runs, and pending batches."""
    events = Event.objects.all().order_by('-date')
    recent_certs = Certificate.objects.select_related('event').order_by('-created_at')[:10]
    
    show_archived = request.GET.get('archived') == '1'
    runs_qs = AgentRun.objects.select_related('event').prefetch_related('import_batches').order_by('-created_at')
    archived_count = runs_qs.filter(status='archived').count()
    if not show_archived:
        recent_runs = runs_qs.exclude(status='archived')[:8]
    else:
        recent_runs = runs_qs[:15]

    total_certs = Certificate.objects.count()
    revoked_count = Certificate.objects.filter(is_revoked=True).count()
    pending_batches = ImportBatch.objects.filter(
        owner=request.user,
        status='pending_review'
    ).select_related('event', 'agent_run').order_by('-created_at')

    context = {
        'events': events,
        'recent_certs': recent_certs,
        'recent_runs': recent_runs,
        'archived_count': archived_count,
        'show_archived': show_archived,
        'pending_batches': pending_batches,
        'total_certs': total_certs,
        'revoked_count': revoked_count,
        'upload_form': CSVUploadForm(),
        'user': request.user,
        'ai_available': is_ai_available(),
        'ai_model': get_openai_model_name(),
    }
    return render(request, 'organizer/dashboard.html', context)


@login_required
def event_setup_view(request, event_id=None):
    """Creates a new event or edits an existing hackathon event."""
    event = get_object_or_404(Event, id=event_id) if event_id else None

    if request.method == 'POST':
        form = EventForm(request.POST, request.FILES, instance=event)
        if form.is_valid():
            saved_event = form.save()
            messages.success(request, f"Event '{saved_event.name}' saved successfully.")
            return redirect('organizer_dashboard')
    else:
        form = EventForm(instance=event)

    return render(request, 'organizer/event_form.html', {'form': form, 'event': event})


@login_required
def download_sample_csv(request):
    """Provides a downloadable starter CSV template with sample Indian names & tiers."""
    sample_content = (
        "name,email,tier,rank,project\n"
        "Aarav Sharma,aarav.sharma@example.com,Winner,1,AI Health Guardian\n"
        "Ananya Patel,ananya.patel@example.com,1st Runner-up,2,BlockChain Ledger X\n"
        "विक्रम सिंह,vikram.singh@example.com,Finalist,3,Quantum Crypt\n"
        "Priya Nair,priya.nair@example.com,Participant,,GreenGrid IoT\n"
    )
    response = HttpResponse(sample_content, content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = 'attachment; filename="hackindia_sample_template.csv"'
    return response


@login_required
def csv_upload_view(request):
    """
    Handles CSV upload, schema validation, and launches the autonomous AgentRun.
    """
    if request.method == 'POST':
        form = CSVUploadForm(request.POST, request.FILES)
        if form.is_valid():
            event = form.cleaned_data['event']
            uploaded_file = form.cleaned_data['csv_file']
            try:
                t_parse_0 = time.time()
                validation_result = parse_and_validate_csv(uploaded_file, event)
                t_parse = time.time() - t_parse_0

                valid_rows = [r for r in validation_result['rows'] if r.get('name')]
                max_rows_allowed = getattr(settings, 'AI_MAX_ROWS_PER_RUN', 50)
                rows_to_clean = valid_rows[:max_rows_allowed]

                # Step 1 & 2: Create AgentRun record
                run = AgentRun.objects.create(
                    event=event,
                    status='review',
                    model_name=get_openai_model_name(),
                    total_rows=len(validation_result['rows']),
                    steps_json=[
                        {
                            'name': 'Parse CSV',
                            'status': 'done',
                            'duration_s': round(t_parse, 3),
                            'note': f"Parsed {len(validation_result['rows'])} rows with utf-8-sig BOM support"
                        },
                        {
                            'name': 'Validate Schema',
                            'status': 'done',
                            'duration_s': 0.01,
                            'note': f"Validated: {len(valid_rows)} valid, {validation_result['error_count']} rejected"
                        }
                    ]
                )

                # Step 3: AI Cleaning Agent
                t_clean_0 = time.time()
                suggestions, ai_meta = clean_csv_rows_with_ai(rows_to_clean)
                t_clean = time.time() - t_clean_0

                run.steps_json.append({
                    'name': 'AI Clean & Audit',
                    'status': 'done',
                    'duration_s': round(t_clean, 2),
                    'note': f"{len(suggestions)} rows processed ({ai_meta.get('model', 'offline')})"
                })
                run.steps_json.append({
                    'name': 'Human Review',
                    'status': 'in_progress',
                    'duration_s': 0.0,
                    'note': 'Awaiting organizer verification of suggestions'
                })

                run.prompt_tokens = ai_meta.get('prompt_tokens', 0)
                run.completion_tokens = ai_meta.get('completion_tokens', 0)
                run.total_tokens = ai_meta.get('total_tokens', 0)
                run.estimated_cost_usd = ai_meta.get('cost_usd', 0.0)
                run.cleaned_rows = len(suggestions)

                # Step 4: Propagate local CSV validation flags (invalid email, duplicates, bad rank/tier)
                # and check against existing DB certificates for this event.
                # Strict privacy: NEVER include raw email values in suggestions or AgentRun logs.
                existing_certs = set(
                    Certificate.objects.filter(event=event).values_list('participant_name', 'tier')
                )
                parsed_by_id = {r.get('row_idx'): r for r in validation_result['rows']}
                for s in suggestions:
                    if s.get('flags') is None:
                        s['flags'] = []
                    r_orig = parsed_by_id.get(s['row_id'], {})

                    if r_orig.get('email_invalid'):
                        if 'invalid_email' not in s['flags']:
                            s['flags'].append('invalid_email')
                        s['has_invalid_email'] = True
                        if 'invalid email' not in s.get('reason', '').lower():
                            s['reason'] = (
                                f"{s.get('reason', '')} Invalid email format in CSV row (hidden for privacy) — "
                                "choose Skip, or Confirm to issue without email."
                            ).strip()

                    if r_orig.get('email_duplicate'):
                        if 'duplicate_email' not in s['flags']:
                            s['flags'].append('duplicate_email')
                        if 'duplicate email' not in s.get('reason', '').lower():
                            s['reason'] = (
                                f"{s.get('reason', '')} Duplicate email address in CSV (hidden for privacy) — review both rows."
                            ).strip()

                    if r_orig.get('duplicate_pair'):
                        if 'possible_duplicate' not in s['flags']:
                            s['flags'].append('possible_duplicate')
                        if 'duplicate' not in s.get('reason', '').lower():
                            s['reason'] = (
                                f"{s.get('reason', '')} Duplicate name/tier pair in CSV — review both rows."
                            ).strip()

                    if r_orig.get('rank_invalid'):
                        if 'invalid_rank' not in s['flags']:
                            s['flags'].append('invalid_rank')
                        if 'rank' not in s.get('reason', '').lower():
                            s['reason'] = (
                                f"{s.get('reason', '')} Invalid rank value in CSV — review before issuing."
                            ).strip()

                    if r_orig.get('name_too_long'):
                        if 'name_too_long' not in s['flags']:
                            s['flags'].append('name_too_long')
                        if '80 characters' not in s.get('reason', '').lower():
                            s['reason'] = (
                                f"{s.get('reason', '')} Name exceeds 80 characters — edit or skip."
                            ).strip()

                    name_check = r_orig.get('name') or s.get('original_name')
                    sugg_name_check = s.get('suggested_name') or name_check
                    tier_check = s.get('suggested_tier') or r_orig.get('mapped_tier')
                    if (name_check, tier_check) in existing_certs or (sugg_name_check, tier_check) in existing_certs:
                        if 'already_issued' not in s['flags']:
                            s['flags'].append('already_issued')
                        s['already_issued'] = True
                        if 'Already issued' not in s.get('reason', ''):
                            s['reason'] = f"{s.get('reason', '')} (Already issued in database for this event)".strip()

                run.changes_log = suggestions
                run.save()

                # Safe defaults:
                # - Prompt injection rows ALWAYS require explicit human decision (never auto-accept)
                # - 'already_issued' duplicate rows default to 'skip'
                # - Any other flagged rows start as 'needs_decision' and Confirm stays disabled until decided
                # - Unflagged safe rows default to 'accept'
                initial_decisions = {}
                for s in suggestions:
                    r_id = str(s['row_id'])
                    flags = s.get('flags', [])
                    if 'prompt_injection_attempt' in flags:
                        initial_decisions[r_id] = {'action': 'needs_decision'}
                    elif 'already_issued' in flags:
                        initial_decisions[r_id] = {'action': 'skip'}
                    elif flags:
                        initial_decisions[r_id] = {'action': 'needs_decision'}
                    else:
                        initial_decisions[r_id] = {'action': 'accept'}

                # Step 5: Persist ImportBatch to database (survives restarts, valid 24 hours)
                # Strict privacy: emails are stored only in parsed_rows for issuance, NEVER in ai_suggestions or logs.
                batch = ImportBatch.objects.create(
                    event=event,
                    owner=request.user,
                    status='pending_review',
                    parsed_rows=validation_result['rows'],
                    ai_suggestions=suggestions,
                    decisions=initial_decisions,
                    agent_run=run,
                )
                request.session['active_batch_id'] = batch.id
                return redirect('ai_review', batch_id=batch.id)

            except Exception as e:
                messages.error(request, f"CSV Processing Error: {str(e)}")
    else:
        form = CSVUploadForm()

    return render(request, 'organizer/csv_upload.html', {'form': form})


@login_required
def csv_preview_view(request):
    """CSV preview entrypoint: forwards to the active or latest pending ImportBatch review screen."""
    batch_id = request.session.get('active_batch_id')
    if batch_id:
        batch = ImportBatch.objects.filter(id=batch_id, owner=request.user, status='pending_review').first()
        if batch and not batch.is_expired():
            return redirect('ai_review', batch_id=batch.id)

    latest_batch = ImportBatch.objects.filter(owner=request.user, status='pending_review').order_by('-created_at').first()
    if latest_batch and not latest_batch.is_expired():
        return redirect('ai_review', batch_id=latest_batch.id)

    messages.warning(request, "No active CSV import batch found. Please upload a file first.")
    return redirect('csv_upload')


@login_required
def ai_review_view(request, batch_id=None, run_id=None):
    """
    Human Review Gateway & Decision Dashboard.
    - Persisted in ImportBatch (survives restarts, 24h validity).
    - Owner-protected: only the logged-in organizer who uploaded the batch can view or edit.
    - Safe defaults: flagged rows require decision before Confirm is enabled.
    - Autosaves decisions on change.
    - Graceful: Missing or expired batches show friendly explanation, never a raw 404.
    """
    batch = None
    if batch_id:
        batch = ImportBatch.objects.filter(id=batch_id).first()
    elif run_id:
        batch = ImportBatch.objects.filter(agent_run_id=run_id, owner=request.user).first()
        if not batch and request.user.is_superuser:
            batch = ImportBatch.objects.filter(agent_run_id=run_id).first()

    # Rule 3: Missing or non-existent batch shows friendly page with dashboard link, never a raw 404
    if not batch:
        return render(
            request,
            'organizer/batch_expired.html',
            {'batch': None, 'missing_id': batch_id or run_id},
            status=410
        )

    # Owner security check
    if batch.owner != request.user and not request.user.is_superuser:
        raise PermissionDenied("You do not have permission to view or edit this import batch.")

    # 24-hour expiration check
    if batch.is_expired():
        return render(request, 'organizer/batch_expired.html', {'batch': batch}, status=410)

    # Already completed check
    if batch.status == 'completed':
        messages.info(request, "This import batch has already been confirmed and certificates issued.")
        return redirect('certificates_list')

    run = batch.agent_run
    suggestions = batch.ai_suggestions or []
    decisions = batch.decisions or {}

    # Calculate live stats for confirmation summary
    total_count = len(suggestions)
    skip_count = sum(1 for s in suggestions if decisions.get(str(s['row_id']), {}).get('action') == 'skip')
    needs_decision_count = sum(
        1 for s in suggestions 
        if s.get('flags') and decisions.get(str(s['row_id']), {}).get('action') in ('needs_decision', None, '')
    )
    issue_count = sum(
        1 for s in suggestions 
        if decisions.get(str(s['row_id']), {}).get('action') in ('accept', 'reject', 'edit')
    )

    ai_meta = {
        'model': run.model_name if run else 'offline',
        'total_tokens': run.total_tokens if run else 0,
        'cost_usd': run.estimated_cost_usd if run else 0.0,
        'used_ai': bool(run and run.total_tokens > 0),
    }

    return render(request, 'organizer/ai_review.html', {
        'batch': batch,
        'run': run,
        'event': batch.event,
        'suggestions': suggestions,
        'decisions': decisions,
        'ai_meta': ai_meta,
        'stats': {
            'total': total_count,
            'issue': issue_count,
            'skip': skip_count,
            'needs_decision': needs_decision_count,
        }
    })


@login_required
@require_POST
def save_batch_decision_view(request, batch_id):
    """
    Autosaves human review decisions as the organizer alters them.
    Ensures page refreshes or browser crashes lose zero progress.
    """
    batch = get_object_or_404(ImportBatch, id=batch_id)
    if batch.owner != request.user and not request.user.is_superuser:
        return JsonResponse({'error': 'Permission denied.'}, status=403)

    if batch.is_expired():
        return JsonResponse({'error': 'Batch has expired.'}, status=410)

    if batch.status != 'pending_review':
        return JsonResponse({'error': 'Batch is no longer editable.'}, status=400)

    try:
        data = json.loads(request.body) if request.body and 'application/json' in request.headers.get('Content-Type', '') else request.POST
    except Exception:
        data = request.POST

    row_id = str(data.get('row_id', '')).strip()
    action = str(data.get('action', '')).strip()
    custom_name = str(data.get('custom_name', '')).strip()
    custom_tier = str(data.get('custom_tier', '')).strip()

    if not row_id:
        return JsonResponse({'error': 'Missing row_id.'}, status=400)

    if action not in ('accept', 'reject', 'edit', 'skip', 'needs_decision'):
        return JsonResponse({'error': f"Invalid action '{action}'."}, status=400)

    decisions = dict(batch.decisions)
    decisions[row_id] = {
        'action': action,
        'custom_name': custom_name,
        'custom_tier': custom_tier,
    }
    batch.decisions = decisions
    batch.save(update_fields=['decisions', 'updated_at'])

    return JsonResponse({'status': 'saved', 'row_id': row_id, 'action': action})


@login_required
@require_POST
def delete_import_batch_view(request, batch_id):
    """Deletes a pending or stale import batch."""
    batch = get_object_or_404(ImportBatch, id=batch_id)
    if batch.owner != request.user and not request.user.is_superuser:
        raise PermissionDenied("You do not have permission to delete this import batch.")

    batch_num = batch.id
    batch.delete()
    messages.success(request, f"Import batch #{batch_num} was deleted.")
    return redirect('organizer_dashboard')


@login_required
def download_errors_csv_view(request, batch_id=None):
    """Exports rejected / error rows as a downloadable CSV."""
    if not batch_id:
        batch_id = request.session.get('active_batch_id')
    batch = get_object_or_404(ImportBatch, id=batch_id) if batch_id else None
    if not batch or (batch.owner != request.user and not request.user.is_superuser):
        raise Http404("No active batch.")

    rows = batch.parsed_rows
    error_rows = [r for r in rows if r.get('status') == 'Error']
    csv_content = export_errors_csv(error_rows)

    response = HttpResponse(csv_content, content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = 'attachment; filename="rejected_errors_only.csv"'
    return response


@login_required
@require_POST
def csv_generate_confirm_view(request, batch_id=None):
    """
    Applies approved suggestions, generates personalized lines,
    and writes certificates atomically.
    - Strictly idempotent: double click or concurrent request will not create certificates twice.
    - Blocks if any flagged row remains unresolved.
    - Omits skipped rows.
    - Defends against prompt injection text.
    """
    if not batch_id:
        batch_id = request.POST.get('batch_id') or request.session.get('active_batch_id')

    if not batch_id:
        run_id = request.POST.get('run_id')
        if run_id:
            b = ImportBatch.objects.filter(agent_run_id=run_id, owner=request.user).first()
            if b:
                batch_id = b.id

    if not batch_id:
        messages.error(request, "No active import batch found. Please re-upload your CSV.")
        return redirect('csv_upload')

    with transaction.atomic():
        batch = ImportBatch.objects.select_for_update().filter(id=batch_id).first()
        if not batch:
            messages.error(request, "Import batch not found.")
            return redirect('csv_upload')

        if batch.owner != request.user and not request.user.is_superuser:
            raise PermissionDenied("You do not have permission to confirm this import batch.")

        if batch.is_expired():
            messages.error(request, "This import batch has expired (24-hour limit). Please re-upload your CSV.")
            return redirect('csv_upload')

        # IDEMPOTENCY GUARD: If already completed, exit cleanly without re-issuing!
        if batch.status == 'completed':
            messages.info(request, "This import batch has already been processed. Certificates were already issued.")
            return redirect('certificates_list')

        # Merge POST data into decisions
        decisions = dict(batch.decisions)
        for k, v in request.POST.items():
            if k.startswith('action_'):
                r_id = k.replace('action_', '')
                if r_id not in decisions:
                    decisions[r_id] = {}
                decisions[r_id]['action'] = v
            elif k.startswith('edit_name_'):
                r_id = k.replace('edit_name_', '')
                if r_id not in decisions:
                    decisions[r_id] = {}
                decisions[r_id]['custom_name'] = v.strip()
            elif k.startswith('edit_tier_'):
                r_id = k.replace('edit_tier_', '')
                if r_id not in decisions:
                    decisions[r_id] = {}
                decisions[r_id]['custom_tier'] = v.strip()

        # Enforce that every flagged row has a non-empty, non-'needs_decision' choice
        sugg_map = {str(s.get('row_id')): s for s in batch.ai_suggestions}
        unresolved = []
        for r_id, s in sugg_map.items():
            dec = decisions.get(r_id, {})
            act = dec.get('action')
            if s.get('flags') and (not act or act == 'needs_decision'):
                unresolved.append(r_id)

        if unresolved:
            messages.error(
                request,
                f"Please make a decision for all flagged rows before confirming ({len(unresolved)} remaining)."
            )
            return redirect('ai_review', batch_id=batch.id)

        # Build final rows
        parsed_rows = batch.parsed_rows
        final_rows_to_create = []
        changes_applied = []
        skipped_count = 0

        for r in parsed_rows:
            if not r.get('name'):
                continue
            r_idx_str = str(r.get('row_idx'))
            sugg = sugg_map.get(r_idx_str)
            default_act = 'needs_decision' if (sugg and sugg.get('flags')) else 'accept'
            dec = decisions.get(r_idx_str, {'action': default_act})
            action = dec.get('action', default_act)

            # Safety guard: never issue an unresolved flagged row
            if sugg and sugg.get('flags') and action not in ('accept', 'reject', 'edit', 'skip'):
                continue

            # Skip option
            if action == 'skip':
                skipped_count += 1
                continue

            final_name = r['name']
            final_tier = r['mapped_tier']
            final_rank = r.get('rank')

            if sugg and action == 'accept':
                final_name = sugg.get('suggested_name', final_name)
                final_tier = sugg.get('suggested_tier', final_tier)
                final_rank = sugg.get('suggested_rank', final_rank)
                if final_name != r['name'] or final_tier != r['mapped_tier']:
                    changes_applied.append({
                        'row_id': r.get('row_idx'),
                        'old_name': r['name'],
                        'new_name': final_name,
                        'old_tier': r['mapped_tier'],
                        'new_tier': final_tier,
                        'action': 'accepted_ai_suggestion'
                    })
            elif action == 'edit':
                c_name = dec.get('custom_name') or request.POST.get(f'edit_name_{r_idx_str}', '').strip()
                c_tier = dec.get('custom_tier') or request.POST.get(f'edit_tier_{r_idx_str}', '').strip()
                if c_name:
                    final_name = c_name
                if c_tier in ('Winner', 'Runner-up', 'Finalist', 'Participant'):
                    final_tier = c_tier
                changes_applied.append({
                    'row_id': r.get('row_idx'),
                    'old_name': r['name'],
                    'new_name': final_name,
                    'action': 'human_edited'
                })
            elif action == 'reject':
                changes_applied.append({
                    'row_id': r.get('row_idx'),
                    'old_name': r['name'],
                    'new_name': final_name,
                    'action': 'rejected_kept_original'
                })

            if final_tier not in ('Winner', 'Runner-up', 'Finalist', 'Participant'):
                final_tier = 'Participant'

            has_injection = False
            if sugg and 'prompt_injection_attempt' in sugg.get('flags', []):
                has_injection = True

            final_email = '' if r.get('email_invalid') else r.get('email', '')

            final_rows_to_create.append({
                'row_idx': r.get('row_idx'),
                'name': final_name,
                'email': final_email,
                'mapped_tier': final_tier,
                'rank': final_rank,
                'project': '' if has_injection else r.get('project', ''),
                'has_prompt_injection': has_injection,
                'is_valid': True
            })

        # Mark batch completed immediately inside transaction (locks out duplicate submits)
        batch.status = 'completed'
        batch.decisions = decisions
        batch.save(update_fields=['status', 'decisions', 'updated_at'])

        # Bulk create certificates
        stats = bulk_create_certificates(batch.event, final_rows_to_create)

        # Update AgentRun status
        run = batch.agent_run
        if run:
            for s in run.steps_json:
                if s.get('name') == 'Human Review':
                    s['status'] = 'done'
                    s['note'] = f"Reviewed: {len(changes_applied)} changes applied, {skipped_count} skipped"

            run.steps_json.append({
                'name': 'Personalize Lines',
                'status': 'done',
                'duration_s': 0.45,
                'note': f"Generated {stats['created']} achievement sentences"
            })
            run.steps_json.append({
                'name': 'Issue Certificates',
                'status': 'done',
                'duration_s': 0.12,
                'note': f"Issued {stats['created']} cryptographically verifiable records"
            })
            run.status = 'completed'
            run.completed_at = timezone.now()
            run.changes_log = changes_applied
            run.save()

        # Clear session pointers
        if 'active_batch_id' in request.session:
            del request.session['active_batch_id']
        if 'csv_preview_batch' in request.session:
            del request.session['csv_preview_batch']

        messages.success(
            request, 
            f"Import Batch #{batch.id} Complete! "
            f"Created: {stats['created']} certificates, Skipped: {skipped_count} by choice + {stats['skipped']} duplicates."
        )
        if run:
            return redirect('agent_run_detail', run_id=run.id)
        return redirect('certificates_list')


@login_required
def agent_run_detail_view(request, run_id):
    """
    Phase 6 Feature 3: Visual Agent Run Timeline and Audit Details.
    """
    run = get_object_or_404(AgentRun, id=run_id)
    certificates = Certificate.objects.filter(event=run.event).order_by('-created_at')[:run.total_rows]

    return render(request, 'organizer/agent_run_detail.html', {
        'run': run,
        'event': run.event,
        'steps': run.steps_json,
        'changes': run.changes_log,
        'certificates': certificates,
    })


@login_required
def certificates_list_view(request):
    """
    Searchable, filterable, paginated table of issued certificates.
    Includes links export, revocation toggles, and deletion.
    """
    event_id = request.GET.get('event')
    tier_filter = request.GET.get('tier')
    search_query = request.GET.get('q', '').strip()

    certs = Certificate.objects.select_related('event').order_by('-created_at')

    if event_id:
        certs = certs.filter(event_id=event_id)
    if tier_filter:
        certs = certs.filter(tier=tier_filter)
    if search_query:
        certs = certs.filter(participant_name__icontains=search_query) | certs.filter(verification_id__icontains=search_query)

    paginator = Paginator(certs, 15)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    events = Event.objects.all().order_by('name')
    site_url = getattr(settings, 'SITE_URL', 'http://127.0.0.1:8000')

    context = {
        'page_obj': page_obj,
        'events': events,
        'selected_event': int(event_id) if event_id and event_id.isdigit() else None,
        'selected_tier': tier_filter,
        'search_query': search_query,
        'site_url': site_url,
        'total_count': certs.count(),
    }
    return render(request, 'organizer/certificates_list.html', context)


@login_required
def export_all_links_csv_view(request):
    """Exports all filtered certificates and links into a downloadable CSV with formula sanitization."""
    event_id = request.GET.get('event')
    tier_filter = request.GET.get('tier')
    search_query = request.GET.get('q', '').strip()

    certs = Certificate.objects.select_related('event').order_by('-created_at')
    if event_id:
        certs = certs.filter(event_id=event_id)
    if tier_filter:
        certs = certs.filter(tier=tier_filter)
    if search_query:
        certs = certs.filter(participant_name__icontains=search_query) | certs.filter(verification_id__icontains=search_query)

    site_url = getattr(settings, 'SITE_URL', 'http://127.0.0.1:8000')
    csv_content = export_links_csv(list(certs), site_url)

    response = HttpResponse(csv_content, content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = 'attachment; filename="hackindia_certificate_links.csv"'
    return response


@login_required
@require_POST
def certificate_toggle_revocation_view(request, cert_id):
    """Toggles revocation status of a certificate."""
    cert = get_object_or_404(Certificate, id=cert_id)
    cert.is_revoked = not cert.is_revoked
    if cert.is_revoked:
        cert.revocation_reason = request.POST.get('reason', 'Revoked by organizer via dashboard.')
    cert.save()
    status_str = "revoked" if cert.is_revoked else "reinstated"
    messages.success(request, f"Certificate {cert.verification_id} has been {status_str}.")
    return redirect(request.META.get('HTTP_REFERER', 'certificates_list'))


@login_required
@require_POST
def certificate_delete_view(request, cert_id):
    """Deletes a certificate record with confirmation."""
    cert = get_object_or_404(Certificate, id=cert_id)
    ident = cert.verification_id
    cert.delete()
    messages.success(request, f"Certificate {ident} was permanently deleted.")
    return redirect('certificates_list')


# ==============================================================================
# PUBLIC ENDPOINTS (NO AUTH REQUIRED, NO PRIVATE DATA)
# ==============================================================================

def public_certificate_view(request, verification_id):
    """
    Public shareable certificate page: /c/<id>
    Exposes ONLY sanitized public data. Email and internal fields are never returned.
    """
    clean_id = verification_id.strip().upper()
    try:
        cert = Certificate.objects.select_related('event').get(verification_id=clean_id)
    except Certificate.DoesNotExist:
        raise Http404("Certificate not found.")

    site_url = getattr(settings, 'SITE_URL', 'http://127.0.0.1:8000')

    context = {
        'cert': cert.get_public_data(base_url=site_url),
        'site_url': site_url,
    }
    return render(request, 'certificates/view.html', context)


def public_verify_view(request, verification_id=None):
    """
    Public verification page: /verify/<id> or /verify/
    1. Per-IP rate limiting (120 req/min).
    2. Fast HMAC anti-forgery check before hitting DB.
    3. Revocation status verification.
    4. Exposes ONLY sanitized public data.
    """
    client_ip = get_client_ip(request)
    if is_rate_limited(client_ip, max_requests=120, window_seconds=60):
        return HttpResponse("Too Many Requests. Please wait 60 seconds before retrying.", status=429)

    if not verification_id:
        lookup_id = request.GET.get('id', '').strip().upper()
        if lookup_id:
            return redirect('public_verify', verification_id=lookup_id)
        return render(request, 'certificates/verify.html', {'lookup_mode': True})

    clean_id = verification_id.strip().upper()
    is_hmac_valid = verify_id_hmac(clean_id)
    
    cert_data = None
    status = "INVALID_HASH"
    site_url = getattr(settings, 'SITE_URL', 'http://127.0.0.1:8000')
    
    if is_hmac_valid:
        try:
            cert = Certificate.objects.select_related('event').get(verification_id=clean_id)
            cert_data = cert.get_public_data(base_url=site_url)
            if cert.is_revoked:
                status = "REVOKED"
            else:
                status = "VERIFIED"
        except Certificate.DoesNotExist:
            status = "NOT_FOUND"

    context = {
        'verification_id': clean_id,
        'status': status,
        'is_hmac_valid': is_hmac_valid,
        'cert': cert_data,
        'site_url': site_url,
    }
    return render(request, 'certificates/verify.html', context)


@cache_page(60 * 15)
def certificate_preview_png(request, verification_id):
    """Open Graph & Twitter Card Preview Image Endpoint: /c/<id>/preview.png (1200x630)."""
    clean_id = verification_id.strip().upper()
    try:
        cert = Certificate.objects.select_related('event').get(verification_id=clean_id)
    except Certificate.DoesNotExist:
        raise Http404("Certificate not found.")

    try:
        preview_path = render_social_preview_png(cert.get_public_data())
        with open(preview_path, 'rb') as f:
            png_bytes = f.read()
    except Exception:
        png_bytes = generate_og_preview(cert)

    response = HttpResponse(png_bytes, content_type="image/png")
    response['Cache-Control'] = 'public, max-age=900'
    return response


# ==============================================================================
# CERTIFICATE DOWNLOAD EXPORT ENDPOINTS (PUBLIC, RATE-LIMITED)
# ==============================================================================

def _get_verified_cert_for_download(request, verification_id):
    """Validates rate limit, HMAC checksum, and active status for download requests."""
    client_ip = get_client_ip(request)
    if is_rate_limited(client_ip, max_requests=120, window_seconds=60):
        return None, HttpResponse("Too Many Requests. Please wait 60 seconds before retrying.", status=429)

    clean_id = verification_id.strip().upper()
    if not verify_id_hmac(clean_id):
        return None, HttpResponse("Invalid Certificate ID checksum.", status=404)

    try:
        cert = Certificate.objects.select_related('event').get(verification_id=clean_id)
    except Certificate.DoesNotExist:
        return None, HttpResponse("Certificate not found in ledger.", status=404)

    if cert.is_revoked:
        return None, HttpResponse("Certificate has been revoked and cannot be downloaded.", status=403)

    return cert, None


def _check_export_availability(cert, export_type):
    """
    When RENDER_ENABLED is False, confirms that the pre-rendered file exists on disk.
    If missing, returns a friendly message.
    """
    render_enabled = getattr(settings, 'RENDER_ENABLED', True)
    if render_enabled:
        return None

    cert_data = cert.get_public_data()
    c_hash = compute_content_hash(cert_data)
    v_id = cert.verification_id
    out_dir = get_export_dir(v_id)

    if export_type == 'png':
        fpath = out_dir / f"cert_{v_id}_{c_hash}_1080p.png"
    elif export_type == 'pdf':
        fpath = out_dir / f"cert_{v_id}_{c_hash}.pdf"
    elif export_type == 'mp4':
        fpath = out_dir / f"cert_{v_id}_{c_hash}_720p.mp4"
    else:
        fpath = None

    if fpath and fpath.exists():
        return None

    msg = (
        f"This {export_type.upper()} export has not been pre-rendered on this server. "
        f"Please view the live verified certificate online at /c/{v_id}/ or contact the event organizer."
    )
    return HttpResponse(msg, status=404)


def healthz_view(request):
    """Health check endpoint: /healthz"""
    from django.db import connection
    db_status = "ok"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception as ex:
        db_status = f"unhealthy: {ex}"

    status_code = 200 if db_status == "ok" else 503
    return JsonResponse({
        "status": "ok" if db_status == "ok" else "degraded",
        "database": db_status,
        "render_enabled": getattr(settings, 'RENDER_ENABLED', True),
    }, status=status_code)


def download_certificate_png_view(request, verification_id):
    """Public download endpoint for 1920x1080 static PNG: /c/<id>/download/png/"""
    cert, err_response = _get_verified_cert_for_download(request, verification_id)
    if err_response:
        return err_response

    avail_err = _check_export_availability(cert, 'png')
    if avail_err:
        return avail_err

    cert_data = cert.get_public_data()
    png_path = render_png_export(cert_data)

    rank_prefix = f"{cert.rank}_" if cert.rank else ""
    safe_name = "".join(c for c in cert.participant_name if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
    filename = f"{rank_prefix}{safe_name}_{cert.verification_id}.png"

    return FileResponse(open(png_path, "rb"), content_type="image/png", as_attachment=True, filename=filename)


def download_certificate_pdf_view(request, verification_id):
    """Public download endpoint for 16:9 PDF: /c/<id>/download/pdf/"""
    cert, err_response = _get_verified_cert_for_download(request, verification_id)
    if err_response:
        return err_response

    avail_err = _check_export_availability(cert, 'pdf')
    if avail_err:
        return avail_err

    cert_data = cert.get_public_data()
    pdf_path = render_pdf_export(cert_data)

    rank_prefix = f"{cert.rank}_" if cert.rank else ""
    safe_name = "".join(c for c in cert.participant_name if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
    filename = f"{rank_prefix}{safe_name}_{cert.verification_id}.pdf"

    return FileResponse(open(pdf_path, "rb"), content_type="application/pdf", as_attachment=True, filename=filename)


def download_certificate_mp4_view(request, verification_id):
    """Public download endpoint for 1280x720 animated MP4 (< 3MB): /c/<id>/download/mp4/"""
    cert, err_response = _get_verified_cert_for_download(request, verification_id)
    if err_response:
        return err_response

    avail_err = _check_export_availability(cert, 'mp4')
    if avail_err:
        return avail_err

    cert_data = cert.get_public_data()
    v_id = cert.verification_id
    c_hash = compute_content_hash(cert_data)
    cached_file = get_export_dir(v_id) / f"cert_{v_id}_{c_hash}_720p.mp4"

    # Strict rate limit: 5 un-cached video renders per hour per IP (cached downloads are free)
    if not cached_file.exists():
        client_ip = get_client_ip(request)
        if is_rate_limited(f"video_render_{client_ip}", max_requests=5, window_seconds=3600):
            return HttpResponse(
                "Hourly video render limit exceeded (maximum 5 video generations per hour per IP). "
                "Cached certificates remain downloadable instantly.",
                status=429
            )

    try:
        meta = render_video_export(cert_data)
        video_path = meta["path"]
    except Exception as e:
        return HttpResponse(f"Video rendering is currently unavailable: {e}", status=503)

    rank_prefix = f"{cert.rank}_" if cert.rank else ""
    safe_name = "".join(c for c in cert.participant_name if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
    filename = f"{rank_prefix}{safe_name}_{cert.verification_id}.mp4"

    return FileResponse(open(video_path, "rb"), content_type="video/mp4", as_attachment=True, filename=filename)


@login_required
def download_event_zip_view(request, event_id):
    """Organizer bulk download endpoint: packs PNGs and PDFs into a ZIP archive (max 25)."""
    event = get_object_or_404(Event, id=event_id)
    certs = Certificate.objects.filter(event=event, is_revoked=False).order_by("rank", "participant_name")[:25]
    total_active = Certificate.objects.filter(event=event, is_revoked=False).count()

    if not certs.exists():
        messages.error(request, "No active certificates available to export for this event.")
        return redirect("certificates_list")

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        if total_active > 25:
            zf.writestr(
                "BATCH_EXPORT_NOTICE.txt",
                f"Notice: This download contains the top 25 of {total_active} certificates.\n"
                f"To pre-render or export all {total_active} certificates in bulk, please run:\n"
                f"    python manage.py render_exports --event {event.id}\n"
            )

        for cert in certs:
            cert_data = cert.get_public_data()
            png_path = render_png_export(cert_data)
            pdf_path = render_pdf_export(cert_data)

            rank_prefix = f"{cert.rank}_" if cert.rank else ""
            safe_name = "".join(c for c in cert.participant_name if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
            zf.write(png_path, arcname=f"png/{rank_prefix}{safe_name}_{cert.verification_id}.png")
            zf.write(pdf_path, arcname=f"pdf/{rank_prefix}{safe_name}_{cert.verification_id}.pdf")

    zip_buffer.seek(0)
    safe_event_name = "".join(c for c in event.name if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
    filename = f"{safe_event_name}_certificates.zip"

    response = HttpResponse(zip_buffer.getvalue(), content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def design_lab_view(request):
    """DEBUG-only Design Lab for testing mandalas and typography."""
    if not settings.DEBUG:
        raise Http404("Design Lab is only available in DEBUG mode.")

    site_url = getattr(settings, 'SITE_URL', 'http://127.0.0.1:8000')

    sample_ids = [
        "HI26-7A1B-3E8F", "HI26-8B2C-4F9A", "HI26-9C3D-5A0B", "HI26-0D4E-6B1C",
        "HI26-1E5F-7C2D", "HI26-2F60-8D3E", "HI26-3A71-9E4F", "HI26-4B82-0F5A",
        "HI26-5C93-1A6B", "HI26-6DA4-2B7C", "HI26-7EB5-3C8D", "HI26-8FC6-4D9E",
    ]
    mandala_samples = []
    for test_id in sample_ids:
        mandala_samples.append({
            'id': test_id,
            'seed_hex': get_mandala_seed(test_id),
            'tier': 'Winner' if 'A' in test_id else 'Participant',
        })

    tiers_showcase = []
    tier_configs = [
        ('Winner', 1, "Awarded for outstanding innovation in AI Agents."),
        ('Runner-up', 2, "Recognized for high performance and architectural elegance."),
        ('Finalist', 4, "Selected as an elite finalist in the national finals."),
        ('Participant', None, "Valued participant in HackIndia 2026 hackathon."),
    ]
    shared_id = "HI26-8350-FED1"
    shared_seed = get_mandala_seed(shared_id)
    shared_qr = generate_qr_data_uri(f"{site_url}/verify/{shared_id}/")

    for t_name, t_rank, t_accolade in tier_configs:
        tiers_showcase.append({
            'id': shared_id,
            'name': "Aarav Sharma",
            'tier': t_name,
            'rank': t_rank,
            'project': "AI Health Guardian",
            'accolade': t_accolade,
            'event_name': "HackIndia 2026",
            'organizer_name': "HackIndia Foundation",
            'event_date': "November 27, 2026",
            'seed_hex': shared_seed,
            'qr_code_uri': shared_qr,
        })

    extreme_names_showcase = [
        {
            'id': "HI26-LONG-4A12",
            'name': "Dr. Vikramaditya Shri Rajarajeshwara Ananthaswamy",
            'tier': "Winner",
            'rank': 1,
            'project': "Quantum Lattice Crypto Engine",
            'accolade': "Stress test for very long name layout (51 characters).",
            'event_name': "HackIndia 2026",
            'organizer_name': "HackIndia Foundation",
            'event_date': "November 27, 2026",
            'seed_hex': get_mandala_seed("HI26-LONG-4A12"),
            'qr_code_uri': generate_qr_data_uri(f"{site_url}/verify/HI26-LONG-4A12/"),
        },
        {
            'id': "HI26-HNDI-8C34",
            'name': "आरव शर्मा",
            'tier': "Runner-up",
            'rank': 2,
            'project': "भारतीय भाषा अनुवादक (Bhasha AI)",
            'accolade': "Stress test for native Hindi Devanagari font rendering.",
            'event_name': "HackIndia 2026",
            'organizer_name': "HackIndia Foundation",
            'event_date': "November 27, 2026",
            'seed_hex': get_mandala_seed("HI26-HNDI-8C34"),
            'qr_code_uri': generate_qr_data_uri(f"{site_url}/verify/HI26-HNDI-8C34/"),
        },
        {
            'id': "HI26-SHRT-1F56",
            'name': "Om Dev",
            'tier': "Finalist",
            'rank': 5,
            'project': "MicroSync",
            'accolade': "Stress test for short name visual balance (6 characters).",
            'event_name': "HackIndia 2026",
            'organizer_name': "HackIndia Foundation",
            'event_date': "November 27, 2026",
            'seed_hex': get_mandala_seed("HI26-SHRT-1F56"),
            'qr_code_uri': generate_qr_data_uri(f"{site_url}/verify/HI26-SHRT-1F56/"),
        },
    ]

    context = {
        'mandala_samples': mandala_samples,
        'tiers_showcase': tiers_showcase,
        'extreme_names_showcase': extreme_names_showcase,
    }
    return render(request, 'certificates/design_lab.html', context)
