# Custom exceptions


class RAGError(Exception):
    """Base exception for RAG pipeline errors."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)


class RAGAuthError(RAGError):
    """AI provider authentication failed."""

    def __init__(
        self, message: str = "AI provider authentication failed. Check server GEMINI_API_KEY."
    ) -> None:
        super().__init__(message, status_code=503)


class RAGRateLimitError(RAGError):
    """AI provider rate limit exceeded."""

    def __init__(self, message: str = "AI provider rate limit exceeded. Please retry in a moment.") -> None:
        super().__init__(message, status_code=429)


class RAGTimeoutError(RAGError):
    """AI provider request timed out."""

    def __init__(self, message: str = "AI request timed out. Please try a more focused question.") -> None:
        super().__init__(message, status_code=504)


class RAGUpstreamError(RAGError):
    """AI provider service unavailable."""

    def __init__(self, message: str = "AI service temporarily unavailable. Please retry.") -> None:
        super().__init__(message, status_code=503)
