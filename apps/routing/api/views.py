"""API views for route planning."""

from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema

from .serializers import RouteRequestSerializer, RouteResponseSerializer
from ..services.route_service import (
    RouteDataNotReadyError,
    RoutePlanningService,
    RoutePlanningServiceError,
    RouteGeocodingError,
    RouteRoutingError,
)


class RouteUpstreamError(APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = "The route provider could not complete the request."
    default_code = "route_provider_error"


class RouteDataUnavailableError(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Fuel station data is not ready yet."
    default_code = "fuel_station_data_unavailable"


class RouteView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=RouteRequestSerializer, responses=RouteResponseSerializer)
    def post(self, request, *args, **kwargs):  # noqa: D401, ANN002, ANN003
        serializer = RouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        service = RoutePlanningService()
        try:
            plan = service.plan_route(
                start=serializer.validated_data["start"],
                destination=serializer.validated_data["destination"],
            )
        except RouteDataNotReadyError as exc:
            raise RouteDataUnavailableError(str(exc)) from exc
        except RouteGeocodingError as exc:
            raise ValidationError(str(exc)) from exc
        except RouteRoutingError as exc:
            raise RouteUpstreamError(str(exc)) from exc
        except RoutePlanningServiceError as exc:
            raise RouteUpstreamError(str(exc)) from exc

        return Response(plan, status=status.HTTP_200_OK)
