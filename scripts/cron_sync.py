#!/usr/bin/env python3
"""Cron-friendly sync script. Logs output and exits with appropriate codes."""
import sys
import logging
from datetime import datetime

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("scrawl.cron")

try:
    from scrawl.sync import sync_notes

    log.info("Starting sync")
    result = sync_notes()

    if result["status"] == "error":
        log.error(f"Sync failed: {result['message']}")
        sys.exit(1)

    log.info(f"Sync complete: {result['synced']} synced, {result['skipped']} skipped, {result['total']} total")
except Exception as e:
    log.exception(f"Sync crashed: {e}")
    sys.exit(1)
