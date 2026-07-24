"""HTTP API package for ForgeServe.

The application bootstrap should import ``api_router`` and
``register_exception_handlers`` from this module. Keeping that public surface
small prevents ``main.py`` from depending on individual route modules.
"""

from forgeserve.api.error_handlers import register_exception_handlers
from forgeserve.api.routes import api_router

__all__ = ["api_router", "register_exception_handlers"]
