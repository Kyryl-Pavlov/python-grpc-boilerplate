class ServiceError(Exception):
    """status_code is a fault-code-like string, e.g. "Client.Auth.Expired"."""

    def __init__(self, status_code: str, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


class AuthMissingError(ServiceError):
    def __init__(self, message: str = "Access token required"):
        super().__init__("Client.Auth.Missing", message)


class AuthExpiredError(ServiceError):
    def __init__(self, message: str = "Token has expired — call RefreshToken to renew"):
        super().__init__("Client.Auth.Expired", message)


class AuthInvalidError(ServiceError):
    def __init__(self, message: str = "Token is invalid — re-login required"):
        super().__init__("Client.Auth.Invalid", message)


class ValidationError(ServiceError):
    def __init__(self, message: str):
        super().__init__("Client", message)


class NotFoundError(ServiceError):
    def __init__(self, message: str = "Not found"):
        super().__init__("Client.NotFound", message)


class AlreadyExistsError(ServiceError):
    def __init__(self, message: str):
        super().__init__("Client.AlreadyExists", message)


class InternalError(ServiceError):
    def __init__(self, message: str = "Internal error"):
        super().__init__("Server", message)
