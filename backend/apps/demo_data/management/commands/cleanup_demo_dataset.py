"""Management command for conservative, dry-run-first batch demo dataset cleanup."""

import json

from django.core.management.base import BaseCommand, CommandError

from apps.demo_data.cleanup import DemoCleanupError, cleanup_demo_dataset
from apps.demo_data.safety import DemoDataSafetyError


class Command(BaseCommand):
    help = "Inspect or conservatively delete demo entities owned by a specific DemoImportBatch."

    def add_arguments(self, parser):
        parser.add_argument(
            "--batch",
            dest="batch_id",
            required=True,
            help="Required DemoImportBatch batch_id to inspect or clean up.",
        )
        parser.add_argument(
            "--execute",
            action="store_true",
            default=False,
            help="Perform actual deletion. Defaults to read-only dry-run report if omitted.",
        )
        parser.add_argument(
            "--confirm-batch",
            dest="confirm_batch",
            default=None,
            help="Explicit batch_id confirmation required alongside --execute.",
        )
        parser.add_argument(
            "--include-manually-modified",
            action="store_true",
            default=False,
            help=(
                "Allow deletion even when a batch record was modified after seeding "
                "(still blocks external references)."
            ),
        )

    def handle(self, *args, **options):
        try:
            summary = cleanup_demo_dataset(
                batch_id=options["batch_id"],
                execute=options["execute"],
                confirm_batch=options["confirm_batch"],
                include_manually_modified=options["include_manually_modified"],
            )
        except (DemoCleanupError, DemoDataSafetyError) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(json.dumps(summary, indent=2, sort_keys=True))
