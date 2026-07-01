from app.utils.auth import decode_jwt

from .errors import AuthMissingError


def get_token_from_metadata(context) -> str | None:
    md = dict(context.invocation_metadata())
    auth = md.get("authorization")
    if not auth:
        return None
    return auth[7:] if auth.lower().startswith("bearer ") else auth


def verify_access_token(flask_app, context) -> str:
    token = get_token_from_metadata(context)
    if not token:
        raise AuthMissingError()
    return decode_jwt(flask_app, token, token_type="access")
