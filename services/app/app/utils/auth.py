import jwt as pyjwt

from app.grpc_api.errors import AuthExpiredError, AuthInvalidError


def decode_jwt(flask_app, token: str, token_type: str = "access") -> str:
    try:
        payload = pyjwt.decode(
            token,
            flask_app.config["JWT_SECRET_KEY"],
            algorithms=[flask_app.config.get("JWT_ALGORITHM", "HS256")],
        )
        if payload.get("type") != token_type:
            raise AuthInvalidError(f"Expected {token_type} token")
        return payload["sub"]
    except pyjwt.ExpiredSignatureError:
        raise AuthExpiredError() from None
    except pyjwt.InvalidTokenError:
        raise AuthInvalidError() from None
