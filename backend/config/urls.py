from django.conf import settings
from django.http import FileResponse, Http404
from django.urls import include, path, re_path


def spa(request, *args, **kwargs):
    """Serve the built React app (production). Assets themselves are served by WhiteNoise."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        raise Http404("Frontend build not found. Run the Vite dev server in development.")
    return FileResponse(open(index, "rb"), content_type="text/html")


urlpatterns = [
    path("api/", include("routing.urls")),
    re_path(r"^(?!api/|static/).*$", spa),
]
