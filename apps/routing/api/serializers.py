"""Serializers for the route planning API."""

from __future__ import annotations

from rest_framework import serializers


class RouteRequestSerializer(serializers.Serializer):
    start = serializers.CharField(max_length=255)
    destination = serializers.CharField(max_length=255)


class FuelStopSerializer(serializers.Serializer):
    stop_number = serializers.IntegerField()
    station_name = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()
    price_per_gallon = serializers.FloatField()
    gallons = serializers.FloatField()
    cost = serializers.FloatField()
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()


class RouteGeometrySerializer(serializers.Serializer):
    geometry = serializers.CharField()


class RouteResponseSerializer(serializers.Serializer):
    distance_miles = serializers.FloatField()
    fuel_needed_gallons = serializers.FloatField()
    total_fuel_cost = serializers.FloatField()
    fuel_stops = FuelStopSerializer(many=True)
    route = RouteGeometrySerializer()

