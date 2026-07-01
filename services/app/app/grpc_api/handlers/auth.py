from app_pb2 import LoginData, RefreshTokenData, RegisterData
from flask_jwt_extended import create_access_token, create_refresh_token

from app.extensions import db
from app.logging.logger import AppLogger
from app.models.user import User
from app.utils.auth import decode_jwt

from ..errors import (
    AlreadyExistsError,
    AuthInvalidError,
    AuthMissingError,
    InternalError,
    ServiceError,
    ValidationError,
)


def register(flask_app, context, email, password):
    if not email or not password:
        raise ValidationError("Email and password are required")

    email = email.strip().lower()

    with flask_app.app_context():
        if User.query.filter_by(email=email).first():
            raise AlreadyExistsError("Email already registered")
        try:
            user = User(email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            flask_app.logger_adapter.log(
                "register failed", level=AppLogger.Level.ERROR, exc=e
            )
            raise InternalError("Registration failed") from e

        return RegisterData(user_id=str(user.id))


def login(flask_app, context, email, password):
    if not email or not password:
        raise ValidationError("Email and password are required")

    email = email.strip().lower()

    with flask_app.app_context():
        try:
            user = User.query.filter_by(email=email).first()
            if not user or not user.check_password(password):
                raise AuthInvalidError("Invalid credentials")

            return LoginData(
                access_token=create_access_token(identity=str(user.id)),
                refresh_token=create_refresh_token(identity=str(user.id)),
            )
        except ServiceError:
            raise
        except Exception as e:
            flask_app.logger_adapter.log(
                "login failed", level=AppLogger.Level.ERROR, exc=e
            )
            raise InternalError("Login failed") from e


def refresh_token(flask_app, context, token):
    if not token:
        raise AuthMissingError("Refresh token is required")

    with flask_app.app_context():
        user_id = decode_jwt(flask_app, token, token_type="refresh")
        return RefreshTokenData(access_token=create_access_token(identity=user_id))
