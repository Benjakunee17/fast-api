from slowapi import Limiter
from slowapi.util import get_remote_address

# Counters live in this process's memory, keyed by client IP.
# With several workers/servers, use a shared store: Limiter(..., storage_uri="redis://...").
limiter = Limiter(key_func=get_remote_address)
