from django.contrib import admin
from django.utils import timezone
from .models import Event, Certificate


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('name', 'organizer_name', 'date', 'created_at')
    search_fields = ('name', 'organizer_name')


@admin.action(description="Revoke selected certificates")
def mark_revoked(modeladmin, request, queryset):
    queryset.update(is_revoked=True, revoked_at=timezone.now(), revocation_reason="Revoked via Organizer Admin Panel.")


@admin.action(description="Reinstate / unrevoke selected certificates")
def mark_unrevoked(modeladmin, request, queryset):
    queryset.update(is_revoked=False, revoked_at=None, revocation_reason="")


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ('verification_id', 'participant_name', 'tier', 'rank', 'event', 'is_revoked', 'created_at')
    list_filter = ('is_revoked', 'tier', 'event')
    search_fields = ('verification_id', 'participant_name', 'email')
    actions = [mark_revoked, mark_unrevoked]
    readonly_fields = ('created_at', 'revoked_at')
