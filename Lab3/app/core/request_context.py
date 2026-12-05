"""Data of the current HTTP request that services may need without receiving it as an argument.

A ``ContextVar`` is isolated per request, also when FastAPI runs a synchronous
endpoint in a worker thread, so concurrent requests never see each other's data.
"""

from contextvars import ContextVar

# Recorded in the audit log; ``None`` outside a request (worker, scripts, tests).
client_ip: ContextVar[str | None] = ContextVar("client_ip", default=None)
