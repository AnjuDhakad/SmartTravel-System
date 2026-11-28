from datetime import date

from django.http import JsonResponse
from django.shortcuts import render

from .distance import DistanceError, get_route_distance
from .services import (
    DEFAULT_TRAIN_CLASS, PRIORITIES, TRAIN_CLASSES, ComparisonError,
    compare_train_vs_flight, recommend,
)


def _read_params(request):
    return {
        "origin": request.GET.get("origin", "").strip(),
        "destination": request.GET.get("destination", "").strip(),
        "distance": request.GET.get("distance", "").strip(),  # optional manual override
        "passengers": request.GET.get("passengers", "1").strip() or "1",
        "priority": request.GET.get("priority", "balanced").strip() or "balanced",
    }


def _resolve_distance(params):
    """
    Returns (distance_km, info). A manually typed distance wins; otherwise the
    distance is looked up automatically from the origin and destination.
    info is a RouteDistance for automatic lookups, or None for manual input.
    """
    if params["distance"]:
        return params["distance"], None
    info = get_route_distance(params["origin"], params["destination"])
    return info.km, info


def compare_transport(request):
    """Compare Transport Options page. Results show once a route is submitted."""
    params = _read_params(request)
    context = {"params": params, "priorities": PRIORITIES,
               "result": None, "error": None, "distance_info": None}

    if params["origin"] or params["destination"] or params["distance"]:
        try:
            distance, info = _resolve_distance(params)
            context["distance_info"] = info
            context["result"] = recommend(distance, params["priority"], params["passengers"])
        except (ComparisonError, DistanceError) as exc:
            context["error"] = str(exc)
    return render(request, "comparison/compare.html", context)


def compare_api(request):
    """JSON version: /compare/api/?origin=Indore&destination=Bhopal  (or ?distance=195)"""
    params = _read_params(request)
    try:
        distance, info = _resolve_distance(params)
        result = recommend(distance, params["priority"], params["passengers"])
    except (ComparisonError, DistanceError) as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    data = result.as_dict()
    data.update(origin=params["origin"], destination=params["destination"],
                distance_source=info.source if info else "manual")
    return JsonResponse(data)



def _read_train_flight_params(request):
    params = _read_params(request)
    params["train_class"] = request.GET.get("train_class", DEFAULT_TRAIN_CLASS).strip() or DEFAULT_TRAIN_CLASS
    params["date"] = request.GET.get("date", "").strip()
    return params


def _valid_iso_date(value):
    try:
        date.fromisoformat(value)
        return value
    except (ValueError, TypeError):
        return ""


def _live_options(origin, destination, travel_date):
    """
    Best-effort lookup of real trains / flights using the existing travel
    integrations (RailRadar and OAG). These need API keys, so any failure
    just means "no live data" and the estimate-based comparison still works.
    Returns {"trains": [...], "flights": [...], "notes": [...]} or None.
    """
    if not (origin and destination):
        return None
    travel_date = _valid_iso_date(travel_date)
    live = {"trains": [], "flights": [], "notes": []}
    try:
        from travel.views import get_flight_routes, get_train_routes
    except Exception:  # travel app unavailable
        return None

    try:
        trains, train_error = get_train_routes(origin, destination, travel_date)
        live["trains"] = list(trains or [])[:3]
        if train_error and not live["trains"]:
            live["notes"].append(f"Live train data unavailable: {train_error}")
    except Exception:
        live["notes"].append("Live train data is currently unavailable.")

    try:
        live["flights"] = list(get_flight_routes(origin, destination, travel_date) or [])[:3]
    except Exception:
        live["flights"] = []
    if not live["flights"]:
        live["notes"].append("No live flight data found for these cities.")

    return live if (live["trains"] or live["flights"] or live["notes"]) else None


def compare_train_flight(request):
    """Train vs Flight page: /compare/train-vs-flight/?origin=Bhopal&destination=Delhi"""
    params = _read_train_flight_params(request)
    context = {
        "params": params, "priorities": PRIORITIES, "train_classes": TRAIN_CLASSES,
        "result": None, "error": None, "distance_info": None, "live": None,
    }

    if params["origin"] or params["destination"] or params["distance"]:
        try:
            distance, info = _resolve_distance(params)
            context["distance_info"] = info
            context["result"] = compare_train_vs_flight(
                distance, params["priority"], params["passengers"], params["train_class"])
            context["live"] = _live_options(
                params["origin"], params["destination"], params["date"])
        except (ComparisonError, DistanceError) as exc:
            context["error"] = str(exc)
    return render(request, "comparison/train_flight.html", context)


def compare_train_flight_api(request):
    """JSON: /compare/train-vs-flight/api/?origin=Bhopal&destination=Delhi  (or ?distance=780)"""
    params = _read_train_flight_params(request)
    try:
        distance, info = _resolve_distance(params)
        result = compare_train_vs_flight(
            distance, params["priority"], params["passengers"], params["train_class"])
    except (ComparisonError, DistanceError) as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    data = result.as_dict()
    data.update(origin=params["origin"], destination=params["destination"],
                distance_source=info.source if info else "manual")
    return JsonResponse(data)
