import app_pb2
import app_pb2_grpc

from .envelope import grpc_envelope
from .handlers import auth, cache, events, health, media


def build_servicer(flask_app):
    class AppServicer(app_pb2_grpc.AppServiceServicer):
        @grpc_envelope(app_pb2.GetHealthResponse, flask_app)
        def GetHealth(self, request, context):
            return health.get_health(flask_app, context)

        @grpc_envelope(app_pb2.RegisterResponse, flask_app)
        def Register(self, request, context):
            return auth.register(flask_app, context, request.email, request.password)

        @grpc_envelope(app_pb2.LoginResponse, flask_app)
        def Login(self, request, context):
            return auth.login(flask_app, context, request.email, request.password)

        @grpc_envelope(app_pb2.RefreshTokenResponse, flask_app)
        def RefreshToken(self, request, context):
            return auth.refresh_token(flask_app, context, request.refresh_token)

        @grpc_envelope(app_pb2.PublishEventResponse, flask_app)
        def PublishEvent(self, request, context):
            return events.publish_event(
                flask_app, context, request.event_type, request.payload
            )

        @grpc_envelope(app_pb2.ListEventsResponse, flask_app)
        def ListEvents(self, request, context):
            return events.list_events(flask_app, context)

        @grpc_envelope(app_pb2.UploadMediaResponse, flask_app)
        def UploadMedia(self, request, context):
            return media.upload_media(
                flask_app,
                context,
                request.filename,
                request.file_data,
                request.content_type,
            )

        @grpc_envelope(app_pb2.GetMediaUrlResponse, flask_app)
        def GetMediaUrl(self, request, context):
            return media.get_media_url(flask_app, context, request.media_id)

        @grpc_envelope(app_pb2.CachePingResponse, flask_app)
        def CachePing(self, request, context):
            return cache.cache_ping(flask_app, context)

        @grpc_envelope(app_pb2.CacheTestResponse, flask_app)
        def CacheTest(self, request, context):
            return cache.cache_test(flask_app, context, request.key, request.value)

    return AppServicer()
