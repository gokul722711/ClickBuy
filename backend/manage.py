#!/usr/bin/env python
"""Django management utility for ClickBuy."""

import os
import sys

from config.env import load_env_file


def main():
    """Run administrative tasks."""
    load_env_file()
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
