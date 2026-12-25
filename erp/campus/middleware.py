from django.conf import settings
from django.shortcuts import redirect
from django.urls import resolve

OPEN_PAGES = {"login", "demo_login"}


class SafePages:
    """Tells browsers to load scripts, styles and videos only from this site."""

    POLICY = (
        "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", self.POLICY)
        if request.user.is_authenticated:
            response.setdefault("Cache-Control", "private, no-store")
        return response


class SignedIn:
    """Every page needs a signed-in person, unless it is listed here. Workers have their own key."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        name = resolve(request.path_info).url_name
        if name in OPEN_PAGES or request.path_info.startswith("/worker/"):
            return None
        if not request.user.is_authenticated:
            from django.contrib.auth.views import redirect_to_login

            return redirect_to_login(request.get_full_path())
        if request.user.must_change_password and name not in ("password", "logout"):
            return redirect("password")
        return None


def page_basics(request):
    return {"demo": settings.DEMO}
