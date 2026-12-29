#!/usr/bin/env python3
"""Deploy the claude-clock Worker: plan (dry run), apply, or secrets. See lametric/worker_deploy.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lametric.worker_deploy import main  # noqa: E402

sys.exit(main())
