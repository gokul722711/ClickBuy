"""Management command for Stage 2B extraction, normalization, and media staging."""

import json

from django.core.management.base import BaseCommand, CommandError

from apps.demo_data.manifest import ManifestValidationError
from apps.demo_data.safety import DemoDataSafetyError
from apps.demo_data.staging_pipeline import StagingPipelineError, run_product_staging_pipeline


class Command(BaseCommand):
    help = (
        "Extract, normalize, license-check, and stage the 700-product ClickBuy demo "
        "catalogue without modifying application database tables."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--manifest",
            default=None,
            help="Optional path to manifest JSON.",
        )
        parser.add_argument(
            "--architecture-doc",
            default=None,
            help="Optional path to DEMO_DATA_INGESTION_ARCHITECTURE.md.",
        )
        parser.add_argument(
            "--output-base",
            default=None,
            help="Optional staging base directory override.",
        )
        parser.add_argument(
            "--live-sources",
            action="store_true",
            default=False,
            help="Attempt live HTTP extraction from permitted conditional feeds (cached locally).",
        )
        parser.add_argument(
            "--seed",
            type=int,
            default=20261214,
            help="Deterministic generator seed.",
        )

    def handle(self, *args, **options):
        try:
            summary = run_product_staging_pipeline(
                manifest_path=options["manifest"],
                architecture_doc_path=options["architecture_doc"],
                staging_base_dir=options["output_base"],
                live_sources=options["live_sources"],
                seed=options["seed"],
            )
        except (ManifestValidationError, DemoDataSafetyError, StagingPipelineError) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(json.dumps(summary, indent=2, sort_keys=True))
