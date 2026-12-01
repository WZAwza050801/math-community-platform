"""接口错误。响应体只有 code、message 和可选的 fieldErrors。"""

from __future__ import annotations


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, field_errors: dict | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.field_errors = field_errors or {}

    def body(self) -> dict:
        error = {"code": self.code, "message": self.message}
        if self.field_errors:
            error["fieldErrors"] = self.field_errors
        return {"error": error}
