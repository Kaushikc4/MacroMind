"""Soft-auth middleware.

Resolves the current TrackerUser from session, attaches it to the request,
and redirects to the login page (preserving the intended URL via ?next=)
if no user is selected. Identification only, not authentication —
see TrackerUser docstring for the security note.
"""

from urllib.parse import urlencode

from django.http import HttpResponseRedirect
from django.urls import reverse

from .models import TrackerUser


# URL path prefixes accessible without a selected user.
PUBLIC_PREFIXES = (
    '/login/',
    '/admin/',         # Django admin has its own auth
    '/static/',
    '/foods/search/',  # search is shared, OK to expose
)


class CurrentUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.tracker_user = None
        username = request.session.get('tracker_username')
        if username:
            try:
                request.tracker_user = TrackerUser.objects.get(username=username)
            except TrackerUser.DoesNotExist:
                request.session.pop('tracker_username', None)

        if request.tracker_user is None and not _is_public(request.path):
            login_url = reverse('journal:login')
            # Preserve intended destination so login can bounce back.
            # Only safe-by-construction here — sanitization happens in the
            # login view via url_has_allowed_host_and_scheme.
            next_url = request.get_full_path()
            return HttpResponseRedirect(f'{login_url}?{urlencode({"next": next_url})}')

        return self.get_response(request)


def _is_public(path):
    return any(path.startswith(p) for p in PUBLIC_PREFIXES)
