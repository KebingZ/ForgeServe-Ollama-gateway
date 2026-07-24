from forgeserve.errors import DependencyUnavailableError, ModelTimeoutError


class ModelClientError(DependencyUnavailableError):
    pass


class ModelProtocolError(DependencyUnavailableError):
    pass


__all__ = ["ModelClientError", "ModelProtocolError", "ModelTimeoutError"]
