from __future__ import annotations


class NightWatchError(Exception):
    """Base application error carrying an exact HTTP status and official error code."""

    def __init__(self, status_code: int, code: str, detail: str | None = None) -> None:
        self.status_code = status_code
        self.code = code
        self.detail = detail or code
        super().__init__(self.detail)

    def to_response_body(self) -> dict[str, str]:
        return {"error": self.code}


class MalformedJsonError(NightWatchError):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(400, "MALFORMED_JSON", detail)


class MissingFieldError(NightWatchError):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(400, "MISSING_FIELD", detail)


class InvalidFieldError(NightWatchError):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(400, "INVALID_FIELD", detail)


class UnknownTypeError(NightWatchError):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(400, "UNKNOWN_TYPE", detail)


class UnknownSessionError(NightWatchError):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(400, "UNKNOWN_SESSION", detail)


class UnknownAccountError(NightWatchError):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(400, "UNKNOWN_ACCOUNT", detail)


class PayloadMismatchError(NightWatchError):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(409, "PAYLOAD_MISMATCH", detail)


class StaleSeqError(NightWatchError):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(409, "STALE_SEQ", detail)


class CompilationFailedError(NightWatchError):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(422, "COMPILATION_FAILED", detail)
