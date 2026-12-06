from __future__ import annotations


class DocstateError(Exception):
    """A user-facing error with a stable code and optional location."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        path: str | None = None,
        line: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.path = path
        self.line = line

    def __str__(self) -> str:
        location = self.path or ""
        if self.path and self.line is not None:
            location = f"{self.path}:{self.line}"
        prefix = f"{location}: " if location else ""
        return f"{prefix}error[{self.code}]: {self.message}"


def fail(
    code: str,
    message: str,
    *,
    path: str | None = None,
    line: int | None = None,
) -> None:
    raise DocstateError(code, message, path=path, line=line)

