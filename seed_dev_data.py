"""
Seed script to create the initial superuser from environment variables
and a sample event + certificate.
"""

import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'certificate_agent.settings')
django.setup()

from django.conf import settings
from django.contrib.auth.models import User
from certificates.models import Event, Certificate
from certificates.security import generate_verification_id

admin_username = getattr(settings, 'ADMIN_SEED_USERNAME', 'admin')
admin_password = getattr(settings, 'ADMIN_SEED_PASSWORD', '') or os.getenv('ADMIN_SEED_PASSWORD', '')

# 1. Create or update admin user
user = User.objects.filter(username=admin_username).first()
if not user:
    User.objects.create_superuser(admin_username, 'admin@hackindia.xyz', admin_password)
    print(f"Created superuser: {admin_username}")
else:
    user.set_password(admin_password)
    user.save()
    print(f"Updated superuser password for: {admin_username}")

# 2. Create sample event
event, created = Event.objects.get_or_create(
    name="HackIndia 2026",
    defaults={
        'organizer_name': "HackIndia Foundation",
        'description': "National Flagship Web3 & AI Hackathon",
    }
)
if created:
    print(f"Created event: {event.name}")

# 3. Create sample certificates with valid HMAC
samples = [
    {
        'name': "Aarav Sharma",
        'email': "aarav.sharma@example.com",
        'tier': "Winner",
        'rank': 1,
        'project': "AI Health Guardian",
        'accolade': "Awarded for pioneering excellence in AI-driven healthcare diagnostics."
    },
    {
        'name': "Priya Nair",
        'email': "priya.nair@example.com",
        'tier': "Participant",
        'rank': None,
        'project': "GreenGrid IoT",
        'accolade': "Valued participant in HackIndia 2026 hackathon."
    },
    {
        'name': "आरव शर्मा",
        'email': "aarav.hindi@example.com",
        'tier': "Runner-up",
        'rank': 2,
        'project': "भारतीय भाषा अनुवादक (Bhasha AI)",
        'accolade': "Stress test for native Hindi Devanagari font rendering."
    }
]

for s in samples:
    c_obj = Certificate.objects.filter(participant_name=s['name']).first()
    if not c_obj:
        v_id = generate_verification_id(prefix="HI26")
        c_obj = Certificate.objects.create(
            event=event,
            verification_id=v_id,
            participant_name=s['name'],
            email=s['email'],
            tier=s['tier'],
            rank=s['rank'],
            project_name=s['project'],
            ai_accolade=s['accolade'],
        )
        print(f"Created sample certificate: {c_obj.participant_name} ({c_obj.verification_id}) - {c_obj.tier}")
    else:
        print(f"Sample certificate exists: {c_obj.participant_name} ({c_obj.verification_id}) - {c_obj.tier}")
