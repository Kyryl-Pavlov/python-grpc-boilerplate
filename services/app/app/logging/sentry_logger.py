from __future__ import annotations

from typing import Any

import sentry_sdk


class SentryLogger:
    """Routes log calls to Sentry. info/warn become breadcrumbs; errors become captured events.

    No FlaskIntegration — Flask never serves HTTP in this process (it's used only as an
    internal db/config/app-context container, see grpc_server.py), so the integration's
    request-lifecycle instrumentation would never fire. All reporting here is explicit
    via add_breadcrumb/capture_message, which works integration-less.
    """

    def __init__(
        self, dsn: str, environment: str = "production", traces_sample_rate: float = 0.1
    ) -> None:
        sentry_sdk.init(
            dsn=dsn,
            environment=environment,
            traces_sample_rate=traces_sample_rate,
        )

    def info(self, message: str, data: dict[str, Any] | None = None) -> None:
        sentry_sdk.add_breadcrumb(message=message, level="info", data=data or {})

    def warning(self, message: str, data: dict[str, Any] | None = None) -> None:
        sentry_sdk.add_breadcrumb(message=message, level="warning", data=data or {})

    def error(
        self, message: str, data: dict[str, Any] | None = None, trace: str | None = None
    ) -> None:
        with sentry_sdk.new_scope() as scope:
            if data:
                scope.set_extra("data", data)
            if trace:
                scope.set_extra("trace", trace)
            sentry_sdk.capture_message(message, level="error")
