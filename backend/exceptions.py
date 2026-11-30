"""Domain exceptions mapped cleanly to HTTP responses by the API layer."""


class AppError(Exception):
    """Base application error carrying an HTTP status code and user-facing message."""

    status_code: int = 500

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class RateLimitExceededError(AppError):
    status_code = 429


class PayloadTooLargeError(AppError):
    status_code = 413


class InvalidImageError(AppError):
    status_code = 400


class ModelOutputError(AppError):
    status_code = 500


class DetectionExpiredError(AppError):
    status_code = 404


class NoPotholesError(AppError):
    status_code = 400
