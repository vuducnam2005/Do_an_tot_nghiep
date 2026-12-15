"""Read-only sandbox readiness check. Never prints merchant values, secrets, or DSNs."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "api"))

from dotenv import load_dotenv  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.modules.payments.vnpay import configuration_issues  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--env-file", type=Path, help="Private runtime env file; credentials are never printed.")
    args = parser.parse_args()
    if args.env_file:
        if not args.env_file.is_file():
            print(json.dumps({"status": "PENDING_USER_ACTION", "reason": "ENV_FILE_NOT_FOUND"}))
            return 2
        load_dotenv(args.env_file, override=False)
    try:
        settings = get_settings()
        issues = configuration_issues(settings)
        ready = settings.vnpay_enabled and not issues
        print(json.dumps({
            "status": "SANDBOX_CONFIGURED_NOT_NETWORK_VERIFIED" if ready else "PENDING_USER_ACTION",
            "environment": "sandbox", "enabled": settings.vnpay_enabled,
            "missing_or_invalid_fields": issues, "live_payments_enabled": False,
            "network_called": False,
        }))
        return 0 if ready else 2
    except (ValueError, OSError):
        print(json.dumps({"status": "PENDING_USER_ACTION", "reason": "CONFIG_READ_ERROR"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
