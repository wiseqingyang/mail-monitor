#!/usr/bin/env python3
"""Remove mail-inbox directories older than 30 days."""

import os
import shutil
from datetime import datetime, timedelta

INBOX_DIR = os.path.expanduser("~/.hermes/mail-inbox")
RETENTION_DAYS = 30

def main():
    if not os.path.isdir(INBOX_DIR):
        return

    cutoff = datetime.now() - timedelta(days=RETENTION_DAYS)
    removed = 0

    for entry in os.listdir(INBOX_DIR):
        entry_path = os.path.join(INBOX_DIR, entry)
        if not os.path.isdir(entry_path):
            continue
        try:
            entry_date = datetime.strptime(entry, "%Y-%m-%d")
            if entry_date < cutoff:
                shutil.rmtree(entry_path)
                print(f"Removed: {entry}")
                removed += 1
        except ValueError:
            continue

    if removed:
        print(f"Cleaned {removed} old directories.")
    else:
        print("Nothing to clean.")

if __name__ == "__main__":
    main()
