import logging

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .planner import PlanRequest, plan_trip
from .serializers import PlanRequestSerializer
from .services.tomtom import TomTomError, geocode
from .services.weather import WeatherError

log = logging.getLogger(__name__)


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode_view(request):
    q = request.query_params.get("q", "")
    try:
        return Response(geocode(q))
    except TomTomError as exc:
        return Response({"detail": str(exc)}, status=exc.status)


@api_view(["POST"])
def plan_view(request):
    ser = PlanRequestSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    d = ser.validated_data
    req = PlanRequest(
        origin=(d["origin"]["lat"], d["origin"]["lon"]),
        destination=(d["destination"]["lat"], d["destination"]["lon"]),
        departure=d["departure_at"],
        load_lbs=d["load_lbs"],
        interval_miles=int(d["interval_miles"]),
    )
    try:
        return Response(plan_trip(req))
    except (TomTomError, WeatherError) as exc:
        code = exc.status if isinstance(exc, TomTomError) else status.HTTP_502_BAD_GATEWAY
        return Response({"detail": str(exc)}, status=code)
