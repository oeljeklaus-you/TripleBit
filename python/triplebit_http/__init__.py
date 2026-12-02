"""TripleBit v1 HTTP client. Requires Python 3.10 or newer."""
from .client import ActiveQuery, Client, ServiceError, Table

__version__ = "0.1.0"
__all__ = ["ActiveQuery", "Client", "ServiceError", "Table"]
