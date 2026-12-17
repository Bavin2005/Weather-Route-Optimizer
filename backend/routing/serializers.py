from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .domain.checkpoints import ALLOWED_INTERVALS
from .domain.geometry import haversine_miles

MAX_LOAD_LBS = 80_000  # US federal gross vehicle weight limit
MAX_DEPARTURE_DAYS = 7
PAST_TOLERANCE = timedelta(minutes=10)

# Rough bounds for the US incl. Alaska and Hawaii. Region is limited to the US for now.
US_LAT = (18.0, 72.0)
US_LON = (-180.0, -65.0)


class LocationSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    label = serializers.CharField(required=False, allow_blank=True, max_length=200)

    def validate(self, attrs):
        if not (US_LAT[0] <= attrs["lat"] <= US_LAT[1] and US_LON[0] <= attrs["lon"] <= US_LON[1]):
            raise serializers.ValidationError("Only locations in the United States are supported.")
        return attrs


class PlanRequestSerializer(serializers.Serializer):
    origin = LocationSerializer()
    destination = LocationSerializer()
    departure_at = serializers.DateTimeField()
    load_lbs = serializers.FloatField(min_value=1, max_value=MAX_LOAD_LBS)
    interval_miles = serializers.ChoiceField(choices=ALLOWED_INTERVALS, default=25)

    def validate_departure_at(self, value):
        now = timezone.now()
        if value < now - PAST_TOLERANCE:
            raise serializers.ValidationError("Departure time cannot be in the past.")
        if value > now + timedelta(days=MAX_DEPARTURE_DAYS):
            raise serializers.ValidationError(f"Departure must be within the next {MAX_DEPARTURE_DAYS} days.")
        return value

    def validate(self, attrs):
        o, d = attrs["origin"], attrs["destination"]
        if haversine_miles(o["lat"], o["lon"], d["lat"], d["lon"]) < 1.0:
            raise serializers.ValidationError({"destination": "Origin and destination are the same place."})
        return attrs
