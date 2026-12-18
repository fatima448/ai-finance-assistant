from datetime import datetime

from django.conf import settings
from django.contrib.auth import logout
from django.http import JsonResponse
from django.utils import timezone


class InactivityTimeoutMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            is_background_request = (
                request.path in settings.BACKGROUND_ACTIVITY_PATHS
            )

            if not is_background_request:
                last_activity_value = request.session.get("last_activity")

                if last_activity_value:
                    try:
                        last_activity = datetime.fromisoformat(
                            last_activity_value
                        )
                    except ValueError:
                        last_activity = None

                    if (
                        last_activity
                        and timezone.now() - last_activity
                        > settings.SESSION_INACTIVITY_TIMEOUT
                    ):
                        logout(request)
                        return JsonResponse(
                            {
                                "detail": (
                                    "Your session expired due to inactivity. "
                                    "Please log in again."
                                )
                            },
                            status=401,
                        )

                request.session["last_activity"] = (
                    timezone.now().isoformat()
                )

        return self.get_response(request)