import logging
import time
import uuid

from .models import APIAccessLog


logger = logging.getLogger(__name__)


class APIRequestAuditMiddleware:

    def __init__(self, get_response):

        self.get_response = get_response

    def __call__(self, request):

        request.api_request_id = uuid.uuid4()

        started_at = time.perf_counter()

        response = self.get_response(request)

        if request.path.startswith("/api/"):

            duration = int(
                (time.perf_counter() - started_at) * 1000
            )

            user = getattr(request, "user", None)

            actor = (
                user
                if user and user.is_authenticated
                else None
            )

            partner = getattr(
                request,
                "api_partner",
                None,
            )

            try:

                APIAccessLog.objects.create(
                    request_id=request.api_request_id,
                    partner=partner,
                    actor=actor,
                    method=request.method,
                    path=request.path[:500],
                    status_code=response.status_code,
                    remote_address=request.META.get(
                        "REMOTE_ADDR"
                    ),
                    duration_ms=max(duration, 0),
                )

            except Exception:

                logger.exception(
                    "Failed to record MediCare HMS API audit event."
                )

        response["X-Request-ID"] = str(
            request.api_request_id
        )

        return response