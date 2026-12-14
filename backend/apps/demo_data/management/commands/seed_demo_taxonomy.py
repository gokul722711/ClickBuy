"""Management command to validate the manifest and seed Stage 2A demo taxonomy."""

import json

from django.core.management.base import BaseCommand, CommandError

from apps.demo_data.manifest import ManifestValidationError
from apps.demo_data.safety import DemoDataSafetyError
from apps.demo_data.seeding import DemoSeedConflictError, seed_demo_taxonomy


class Command(BaseCommand):
    help = (
        "Validate the authoritative ClickBuy demo manifest and idempotently seed Stage 2A taxonomy."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--manifest",
            default=None,
            help=(
                "Optional path to dataset manifest JSON "
                "(defaults to docs/demo-data/dataset-manifest.example.json)."
            ),
        )
        parser.add_argument(
            "--architecture-doc",
            default=None,
            help=(
                "Optional path to DEMO_DATA_INGESTION_ARCHITECTURE.md containing "
                "schema & Section 3 taxonomy."
            ),
        )
        parser.add_argument(
            "--batch",
            dest="batch_id",
            default=None,
            help="Explicit batch_id override (defaults to manifest dataset_batch_id).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            default=False,
            help=(
                "Validate and execute inside a rolled-back transaction with ephemeral "
                "media & zero external effects."
            ),
        )
        parser.add_argument(
            "--allow-manifest-upgrade",
            action="store_true",
            default=False,
            help=(
                "Explicitly allow updating an existing batch when manifest_version "
                "or manifest_sha256 changed."
            ),
        )

    def handle(self, *args, **options):
        try:
            summary = seed_demo_taxonomy(
                manifest_path=options["manifest"],
                architecture_doc_path=options["architecture_doc"],
                batch_id=options["batch_id"],
                dry_run=options["dry_run"],
                allow_manifest_upgrade=options["allow_manifest_upgrade"],
            )
        except (ManifestValidationError, DemoDataSafetyError, DemoSeedConflictError) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(json.dumps(summary, indent=2, sort_keys=True))
