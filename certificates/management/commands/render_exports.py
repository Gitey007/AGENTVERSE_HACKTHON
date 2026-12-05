"""
Management command to pre-render certificate exports (PNG, PDF, MP4).
Usage:
    python manage.py render_exports --event 1 --limit 1 --verbose
    python manage.py render_exports --event 1 --format png,pdf --verbose
"""

import time
from django.core.management.base import BaseCommand, CommandError
from certificates.models import Event, Certificate
from exports.renderer import render_png_export, render_pdf_export, render_video_export, check_dev_server


class Command(BaseCommand):
    help = "Pre-renders certificate assets (1080p PNG, 16:9 PDF, and MP4 video) for an event."

    def add_arguments(self, parser):
        parser.add_argument(
            "--event",
            type=int,
            required=True,
            help="ID of the event whose certificates should be pre-rendered."
        )
        parser.add_argument(
            "--format",
            type=str,
            default="all",
            help="Comma-separated list of formats: png, pdf, mp4, all (default: all)."
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Maximum number of certificates to render (0 for all)."
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Force re-rendering even if cached export files exist."
        )
        parser.add_argument(
            "--verbose",
            action="store_true",
            default=True,
            help="Show detailed progress per frame and step."
        )

    def handle(self, *args, **options):
        event_id = options["event"]
        format_opt = options["format"].lower().strip()
        limit = options["limit"]
        force = options["force"]
        verbose = options["verbose"]

        try:
            event = Event.objects.get(id=event_id)
        except Event.DoesNotExist:
            raise CommandError(f"Event with ID {event_id} does not exist.")

        certs = Certificate.objects.filter(event=event, is_revoked=False).order_by("rank", "participant_name")
        total = certs.count()
        if limit > 0:
            certs = certs[:limit]

        self.stdout.write(self.style.MIGRATE_HEADING(
            f"Pre-rendering exports for event: '{event.name}' ({certs.count()} of {total} active certificates)"
        ))

        formats_to_render = set()
        if format_opt == "all":
            formats_to_render = {"png", "pdf", "mp4"}
        else:
            formats_to_render = {f.strip() for f in format_opt.split(",")}

        success_count = 0

        for idx, cert in enumerate(certs, start=1):
            cert_data = cert.get_public_data()
            v_id = cert.verification_id
            name = cert.participant_name
            self.stdout.write(f"\n[{idx}/{certs.count()}] Starting exports for {v_id} ({name}, {cert.tier})...")

            try:
                if "png" in formats_to_render:
                    t0 = time.monotonic()
                    png_path = render_png_export(cert_data, force_rebuild=force, verbose=verbose)
                    t_png = time.monotonic() - t0
                    self.stdout.write(self.style.SUCCESS(f"   ✓ PNG rendered in {t_png:.2f}s: {png_path}"))

                if "pdf" in formats_to_render:
                    t0 = time.monotonic()
                    pdf_path = render_pdf_export(cert_data, force_rebuild=force, verbose=verbose)
                    t_pdf = time.monotonic() - t0
                    self.stdout.write(self.style.SUCCESS(f"   ✓ PDF rendered in {t_pdf:.2f}s: {pdf_path}"))

                if "mp4" in formats_to_render:
                    t0 = time.monotonic()
                    meta = render_video_export(cert_data, force_rebuild=force, verbose=verbose)
                    t_mp4 = time.monotonic() - t0
                    cached_str = " (cached)" if meta.get("cached") else ""
                    self.stdout.write(self.style.SUCCESS(
                        f"   ✓ MP4 rendered in {t_mp4:.2f}s: {meta['path']} "
                        f"({meta['size_mb']} MB, {meta.get('size_bytes')} bytes){cached_str}"
                    ))

                success_count += 1
            except Exception as e:
                self.stderr.write(self.style.ERROR(f"   ✗ Error rendering {v_id}: {e}"))
                raise

        self.stdout.write(self.style.SUCCESS(
            f"\nFinished pre-rendering {success_count} / {certs.count()} certificates successfully!"
        ))
