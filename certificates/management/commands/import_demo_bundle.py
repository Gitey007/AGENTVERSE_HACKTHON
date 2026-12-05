"""
Management command: import_demo_bundle
Restores events, certificates (preserving verification IDs and AI accolades),
and unpacks pre-rendered media from a demo bundle ZIP archive.
"""

import json
import zipfile
from pathlib import Path
from django.core.management.base import BaseCommand
from django.conf import settings
from django.db import transaction
from certificates.models import Event, Certificate


class Command(BaseCommand):
    help = "Imports demo events, certificates, and pre-rendered media from a bundle ZIP archive."

    def add_arguments(self, parser):
        parser.add_argument(
            "bundle_path",
            type=str,
            nargs="?",
            default=None,
            help="Path to demo bundle ZIP file (default: demo_bundle_hackindia.zip in project root)",
        )
        parser.add_argument(
            "--overwrite",
            action="store_true",
            help="Overwrite existing certificates with matching verification IDs",
        )

    def handle(self, *args, **options):
        bundle_arg = options.get("bundle_path")
        overwrite = options.get("overwrite", False)

        base_dir = Path(settings.BASE_DIR)
        media_root = Path(settings.MEDIA_ROOT)

        if bundle_arg:
            bundle_path = Path(bundle_arg).resolve()
        else:
            bundle_path = base_dir / "demo_bundle_hackindia.zip"

        if not bundle_path.exists():
            self.stderr.write(self.style.ERROR(f"Bundle file not found: {bundle_path}"))
            return

        self.stdout.write(f"Reading bundle from: {bundle_path}...")

        with zipfile.ZipFile(bundle_path, "r") as zf:
            if "bundle_manifest.json" not in zf.namelist():
                self.stderr.write(self.style.ERROR("Invalid bundle: missing bundle_manifest.json"))
                return

            manifest_data = json.loads(zf.read("bundle_manifest.json").decode("utf-8"))
            events_data = manifest_data.get("events", [])

            restored_events = 0
            restored_certs = 0
            unpacked_media = 0

            with transaction.atomic():
                for ev_info in events_data:
                    event, created = Event.objects.get_or_create(
                        name=ev_info["name"],
                        defaults={
                            "organizer_name": ev_info.get("organizer_name", ""),
                            "date": ev_info.get("date"),
                            "location": ev_info.get("location", ""),
                            "description": ev_info.get("description", ""),
                            "signatory_name": ev_info.get("signatory_name", "Head of Jury"),
                            "signatory_title": ev_info.get("signatory_title", "Hackathon Organizer"),
                        }
                    )
                    restored_events += 1

                    for c_info in ev_info.get("certificates", []):
                        v_id = c_info["verification_id"]
                        existing = Certificate.objects.filter(verification_id=v_id).first()

                        if existing and not overwrite:
                            continue

                        cert_defaults = {
                            "event": event,
                            "participant_name": c_info["participant_name"],
                            "email": c_info.get("email", ""),
                            "tier": c_info["tier"],
                            "rank": c_info.get("rank"),
                            "project_name": c_info.get("project_name", ""),
                            "achievement_line": c_info.get("achievement_line", ""),
                            "ai_accolade": c_info.get("ai_accolade", c_info.get("achievement_line", "")),
                            "ai_generated": c_info.get("ai_generated", False),
                            "is_revoked": c_info.get("is_revoked", False),
                            "revocation_reason": c_info.get("revocation_reason", ""),
                        }

                        if existing and overwrite:
                            for k, v in cert_defaults.items():
                                setattr(existing, k, v)
                            existing.save()
                        else:
                            Certificate.objects.create(verification_id=v_id, **cert_defaults)

                        restored_certs += 1

            # Extract media files
            for member in zf.namelist():
                if member.startswith("media/exports/"):
                    rel_path = member[len("media/"):]
                    target_file = media_root / rel_path
                    target_file.parent.mkdir(parents=True, exist_ok=True)
                    with open(target_file, "wb") as f_out:
                        f_out.write(zf.read(member))
                    unpacked_media += 1

        self.stdout.write(self.style.SUCCESS(
            f"Successfully imported demo bundle:\n"
            f"  • Events restored:       {restored_events}\n"
            f"  • Certificates restored: {restored_certs}\n"
            f"  • Media files unpacked:  {unpacked_media}\n"
            f"Pre-rendered exports are ready to serve with RENDER_ENABLED=0."
        ))
