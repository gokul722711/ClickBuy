"""Management command to safely import Stage 2B staged canonical catalogue into ClickBuy."""

import json

from django.core.management.base import BaseCommand, CommandError

from apps.catalog.services import CatalogServiceError
from apps.demo_data.catalog_importer import CatalogImportError, import_demo_catalog
from apps.demo_data.manifest import ManifestValidationError
from apps.demo_data.safety import DemoDataSafetyError


class Command(BaseCommand):
    help = (
        "Validate staging artifacts and import canonical products, variants, and media "
        "into the intended demo PostgreSQL database."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--manifest",
            default=None,
            help="Optional manifest JSON path.",
        )
        parser.add_argument(
            "--architecture-doc",
            default=None,
            help="Optional architecture markdown path.",
        )
        parser.add_argument(
            "--staging-dir",
            default=None,
            help="Optional Stage 2B staging directory override.",
        )
        parser.add_argument(
            "--batch",
            dest="batch_id",
            default=None,
            help="Explicit DemoImportBatch batch_id override.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            default=False,
            help="Validate and execute inside a rolled-back savepoint + temporary media storage.",
        )
        parser.add_argument(
            "--confirm-demo-import",
            action="store_true",
            default=False,
            help="Required confirmation flag when persisting demo records outside --dry-run.",
        )
        parser.add_argument(
            "--allow-manifest-upgrade",
            action="store_true",
            default=False,
            help="Explicitly allow updating an existing batch with a new manifest digest/version.",
        )

    def handle(self, *args, **options):
        try:
            summary = import_demo_catalog(
                manifest_path=options["manifest"],
                architecture_doc_path=options["architecture_doc"],
                staging_dir=options["staging_dir"],
                batch_id=options["batch_id"],
                dry_run=options["dry_run"],
                confirm_demo_import=options["confirm_demo_import"],
                allow_manifest_upgrade=options["allow_manifest_upgrade"],
            )
        except (
            CatalogImportError,
            CatalogServiceError,
            DemoDataSafetyError,
            ManifestValidationError,
        ) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(json.dumps(summary, indent=2, sort_keys=True))
