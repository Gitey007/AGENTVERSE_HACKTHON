"""
Data models for The Certificate Agent.
Strict separation: Public views ONLY receive sanitized fields.
Private data (email, internal notes) is never exposed.
Includes revocation status, dates, and reasons.
"""

from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User
from datetime import timedelta
from .security import generate_verification_id, get_mandala_seed, generate_qr_data_uri


class Event(models.Model):
    name = models.CharField(max_length=200, default="HackIndia 2026")
    organizer_name = models.CharField(max_length=200, default="HackIndia Foundation")
    date = models.DateField(default=timezone.now)
    location = models.CharField(max_length=200, blank=True, default="Bengaluru, India")
    logo = models.ImageField(upload_to="event_logos/", blank=True, null=True)
    signatory_name = models.CharField(max_length=200, default="HackIndia Jury Chairperson")
    signatory_title = models.CharField(max_length=200, default="Official Hackathon Jury")
    description = models.TextField(blank=True, default="National Flagship Web3 & AI Hackathon")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.date})"


class Certificate(models.Model):
    TIER_CHOICES = [
        ('Winner', 'Winner'),
        ('Runner-up', 'Runner-up'),
        ('Finalist', 'Finalist'),
        ('Participant', 'Participant'),
    ]

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='certificates')
    verification_id = models.CharField(max_length=50, unique=True, db_index=True)
    participant_name = models.CharField(max_length=200)
    
    # PRIVATE FIELD - Never serialize or render on public pages /c/ or /verify/
    email = models.EmailField(blank=True, default="")
    
    tier = models.CharField(max_length=50, choices=TIER_CHOICES, default='Participant')
    rank = models.PositiveIntegerField(null=True, blank=True)
    project_name = models.CharField(max_length=200, blank=True)
    ai_accolade = models.CharField(max_length=300, blank=True)
    achievement_line = models.CharField(max_length=120, blank=True, default="")
    ai_generated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    # Revocation Management
    is_revoked = models.BooleanField(default=False, db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revocation_reason = models.TextField(blank=True, default="")

    def save(self, *args, **kwargs):
        if not self.verification_id:
            self.verification_id = generate_verification_id(prefix="HI26")
        if self.is_revoked and not self.revoked_at:
            self.revoked_at = timezone.now()
        elif not self.is_revoked:
            self.revoked_at = None
        super().save(*args, **kwargs)

    def get_public_data(self, base_url: str = None) -> dict:
        """
        Returns ONLY public fields. Guaranteed zero leak of email or internal metadata.
        Includes deterministic mandala seed, high-contrast QR data-URI, and revocation info.
        """
        from django.conf import settings
        base = (base_url or getattr(settings, 'SITE_URL', 'http://127.0.0.1:8000')).rstrip('/')
        verify_url = f"{base}/verify/{self.verification_id}/"
        preview_url = f"{base}/c/{self.verification_id}/preview.png"
        canonical_url = f"{base}/c/{self.verification_id}/"

        return {
            'id': self.verification_id,
            'name': self.participant_name,
            'tier': self.tier,
            'rank': self.rank,
            'project': self.project_name,
            'accolade': self.achievement_line or self.ai_accolade or f"Recognized for outstanding achievement at {self.event.name}.",
            'achievement_line': self.achievement_line or self.ai_accolade or f"Recognized for outstanding achievement at {self.event.name}.",
            'ai_generated': self.ai_generated,
            'event_name': self.event.name,
            'organizer_name': self.event.organizer_name,
            'event_date': self.event.date.strftime("%B %d, %Y") if self.event.date else "",
            'signatory_name': self.event.signatory_name,
            'signatory_title': self.event.signatory_title,
            'location': self.event.location,
            'seed_hex': get_mandala_seed(self.verification_id),
            'qr_code_uri': generate_qr_data_uri(verify_url),
            'verify_url': verify_url,
            'preview_url': preview_url,
            'canonical_url': canonical_url,
            'is_revoked': self.is_revoked,
            'revoked_at': self.revoked_at.strftime("%B %d, %Y") if self.revoked_at else "",
            'revocation_reason': self.revocation_reason or "Certificate was revoked by the organizer.",
        }

    def __str__(self):
        status_suffix = " [REVOKED]" if self.is_revoked else ""
        return f"{self.verification_id} - {self.participant_name} ({self.tier}){status_suffix}"


class AgentRun(models.Model):
    """
    Phase 6: Tracks autonomous AI agent execution runs, step timelines,
    token usage, estimated cost, and audit change logs.
    """
    STATUS_CHOICES = (
        ('in_progress', 'In Progress'),
        ('review', 'Awaiting Human Review'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('archived', 'Archived'),
    )

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='agent_runs')
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='in_progress')
    model_name = models.CharField(max_length=50, default='gpt-4o-mini')
    total_rows = models.IntegerField(default=0)
    cleaned_rows = models.IntegerField(default=0)
    prompt_tokens = models.IntegerField(default=0)
    completion_tokens = models.IntegerField(default=0)
    total_tokens = models.IntegerField(default=0)
    estimated_cost_usd = models.DecimalField(max_digits=8, decimal_places=5, default=0.0)
    steps_json = models.JSONField(default=list)
    changes_log = models.JSONField(default=list)

    class Meta:
        ordering = ['-created_at']

    @property
    def latest_batch(self):
        """Returns the most recent associated ImportBatch, if any."""
        return self.import_batches.order_by('-created_at').first()

    def __str__(self):
        return f"AgentRun #{self.id} - {self.event.name} ({self.status})"


class ImportBatch(models.Model):
    """
    Persists uploaded CSV data and AI review state across server restarts.
    Valid for 24 hours. Stores parsed rows, AI suggestions, and organizer decisions.
    Strict privacy: Never stores email addresses in ai_suggestions or logs.
    """
    STATUS_CHOICES = (
        ('pending_review', 'Pending Review'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    )

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='import_batches')
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='import_batches')
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='pending_review')
    parsed_rows = models.JSONField(default=list)
    ai_suggestions = models.JSONField(default=list)
    decisions = models.JSONField(default=dict)
    agent_run = models.ForeignKey(AgentRun, on_delete=models.SET_NULL, null=True, blank=True, related_name='import_batches')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def is_expired(self) -> bool:
        """Returns True if the batch was created more than 24 hours ago."""
        return timezone.now() > self.created_at + timedelta(hours=24)

    def time_remaining_hours(self) -> float:
        """Returns approximate remaining hours before expiration."""
        expiry = self.created_at + timedelta(hours=24)
        rem = (expiry - timezone.now()).total_seconds() / 3600.0
        return max(0.0, round(rem, 1))

    def __str__(self):
        return f"ImportBatch #{self.id} - {self.event.name} ({self.status})"
