"""
Management command: export_demo_bundle
Packages event data, certificates (with AI lines), and pre-rendered export media
into a single portable ZIP archive for deployment on hosts with RENDER_ENABLED=0.
"""

import json
import zipfile
from pathlib import Path
from django.core.management.base import BaseCommand
from django.conf import settings
from certificates.models import Event, Certificate


class Command(BaseCommand):
    help = "Packages demo events, certificates, and pre-rendered media into a deployable demo bundle ZIP."

    def add_arguments(self, parser):
        parser.add_argument(
            "--event-id",
            type=int,
            default=None,
            help="Specific Event ID to export (default: all events)",
        )
        parser.add_argument(
            "--output",
            type=str,
            default=None,
            help="Output ZIP file path (default: demo_bundle_hackindia.zip in project root)",
        )

    def handle(self, *args, **options):
        event_id = options.get("event_id")
        out_path_str = options.get("output")

        base_dir = Path(settings.BASE_DIR)
        media_root = Path(settings.MEDIA_ROOT)
        
        if out_path_str:
            zip_dest = Path(out_path_str).resolve()
        else:
            zip_dest = base_dir / "demo_bundle_hackindia.zip"

        if event_id:
            events = Event.objects.filter(id=event_id)
        else:
            events = Event.objects.all()

        if not events.exists():
            self.stderr.write(self.style.ERROR("No events found to export."))
            return

        manifest = {
            "version": "1.0",
            "exported_at": str(settings.TIME_ZONE),
            "events": []
        }

        total_certs = 0
        media_files_included = 0

        # Build manifest structure
        for ev in events:
            ev_data = {
                "id": ev.id,
                "name": ev.name,
                "organizer_name": ev.organizer_name,
                "date": str(ev.date),
                "location": ev.location,
                "description": ev.description,
                "signatory_name": ev.signatory_name,
                "signatory_title": ev.signatory_title,
                "certificates": []
            }

            certs = ev.certificates.all()
            total_certs += certs.count()

            for c in certs:
                ev_data["certificates"].append({
                    "verification_id": c.verification_id,
                    "participant_name": c.participant_name,
                    "email": c.email,
                    "tier": c.tier,
                    "rank": c.rank,
                    "project_name": c.project_name,
                    "achievement_line": c.achievement_line,
                    "ai_accolade": c.ai_accolade,
                    "ai_generated": c.ai_generated,
                    "is_revoked": c.is_revoked,
                    "revocation_reason": c.revocation_reason,
                })

            manifest["events"].append(ev_data)

        # Write ZIP bundle
        self.stdout.write(f"Packaging {events.count()} event(s) and {total_certs} certificate(s)...")

        with zipfile.ZipFile(zip_dest, "w", zipfile.ZIP_DEFLATED) as zf:
            # 1. Manifest
            zf.writestr("bundle_manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))

            # 2. Pre-rendered exports
            for ev in manifest["events"]:
                for c in ev["certificates"]:
                    v_id = c["verification_id"]
                    cert_dir = media_root / "exports" / v_id
                    if cert_dir.exists():
                        for media_file in cert_dir.glob("*"):
                            if media_file.is_file():
                                arc_name = f"media/exports/{v_id}/{media_file.name}"
                                zf.write(media_file, arc_name)
                                media_files_included += 1

        size_mb = zip_dest.stat().st_size / (1024 * 1024)
        self.stdout.write(self.style.SUCCESS(
            f"Successfully created demo bundle:\n"
            f"  • Path:        {zip_dest}\n"
            f"  • Size:        {size_mb:.2f} MB\n"
            f"  • Events:      {events.count()}\n"
            f"  • Certs:       {total_certs}\n"
            f"  • Media files: {media_files_included}"
        ))
