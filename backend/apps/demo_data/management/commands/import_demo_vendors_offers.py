"""Management command to execute Stage 2D demo vendor, application, and offer import."""

import json

from django.core.management.base import BaseCommand, CommandError

from apps.catalog.services import CatalogServiceError
from apps.demo_data.manifest import ManifestValidationError
from apps.demo_data.safety import DemoDataSafetyError
from apps.demo_data.vendor_offer_importer import (
    VendorOfferImportError,
    import_demo_vendors_and_offers,
)
from apps.shipping.services import ShippingServiceError
from apps.vendors.services import VendorServiceError


class Command(BaseCommand):
    help = (
        "Provision 100 fictional vendors, 6 onboarding applicants, 1,000 offers, "
        "and inventory on top of the completed Stage 2C catalogue batch."
    )

    def add_arguments(self, parser):
        parser.add_argument("--manifest", default=None, help="Optional manifest JSON path.")
        parser.add_argument(
            "--architecture-doc",
            default=None,
            help="Optional architecture markdown path.",
        )
        parser.add_argument("--staging-dir", default=None, help="Optional Stage 2B directory.")
        parser.add_argument("--batch", dest="batch_id", default=None, help="Batch ID override.")
        parser.add_argument(
            "--dry-run",
            action="store_true",
            default=False,
            help="Validate and execute inside a rolled-back savepoint + ephemeral storage.",
        )
        parser.add_argument(
            "--confirm-demo-import",
            action="store_true",
            default=False,
            help="Required confirmation flag when persisting outside --dry-run.",
        )
        parser.add_argument(
            "--allow-manifest-upgrade",
            action="store_true",
            default=False,
            help="Allow updating batch manifest version/digest explicitly.",
        )

    def handle(self, *args, **options):
        try:
            summary = import_demo_vendors_and_offers(
                manifest_path=options["manifest"],
                architecture_doc_path=options["architecture_doc"],
                staging_dir=options["staging_dir"],
                batch_id=options["batch_id"],
                dry_run=options["dry_run"],
                confirm_demo_import=options["confirm_demo_import"],
                allow_manifest_upgrade=options["allow_manifest_upgrade"],
            )
        except (
            VendorOfferImportError,
            VendorServiceError,
            CatalogServiceError,
            ShippingServiceError,
            DemoDataSafetyError,
            ManifestValidationError,
        ) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(json.dumps(summary, indent=2, sort_keys=True))
