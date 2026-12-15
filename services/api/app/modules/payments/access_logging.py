"""Keep callback query strings out of Uvicorn access logs; preserve normal access logs."""

import logging
from urllib.parse import urlsplit

_CALLBACK_PATHS = frozenset(
    {
        "/api/v1/payments/vnpay/ipn",
        "/api/v1/payments/vnpay/return",
        "/api/v1/commerce/payments/vnpay/sandbox/ipn",
        "/api/v1/commerce/payments/vnpay/live/ipn",
        "/api/v1/storefront/payments/vnpay/return-status",
    }
)


class VnpayCallbackLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            path = urlsplit(args[2]).path
            if path in _CALLBACK_PATHS:
                record.args = (*args[:2], path, *args[3:])
        return True


def install_callback_log_filter() -> None:
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(item, VnpayCallbackLogFilter) for item in logger.filters):
        logger.addFilter(VnpayCallbackLogFilter())
