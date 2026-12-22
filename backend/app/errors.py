from fastapi import Request
from fastapi.responses import JSONResponse


class CommerceError(Exception):
    """A business-rule failure with a stable machine-readable code.

    The REST API turns it into JSON; the MCP server (later) turns it into a tool error the
    agent can read and react to. One error type means both surfaces behave identically.
    """

    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


async def commerce_error_handler(_: Request, exc: CommerceError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"error": {"code": exc.code, "message": exc.message}})