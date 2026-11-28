"""
Comparison logic for the Smart Recommendation & Comparison module.

Pure Python (no Django imports) so it is easy to unit-test and to reuse from
the AI agent or from teammates' route code.

Pipeline:
    distance -> build_options()  (cost / time / CO2 / comfort per mode)
             -> score_options()  (min-max normalise + weighted score)
             -> recommend()      (best option + human-readable reasons)

A dedicated Train vs Flight head-to-head lives at the bottom of this file
(compare_train_vs_flight).

All money is in INR, time in minutes, CO2 in kg. Numbers are rough
estimates for India and can be tuned in TRANSPORT_MODES.
"""
import math
from dataclasses import dataclass, field

CITY_THRESHOLD_KM = 30  #


TRANSPORT_MODES = {
    "walk": {
        "label": "Walking", "icon": "🚶",
        "speed_city": 5, "speed_highway": 5,
        "base_cost": 0, "cost_per_km": 0,
        "overhead_min": 0, "co2_g_per_km": 0, "comfort": 4,
        "min_km": 0, "max_km": 5, "per_vehicle": False,
    },
    "bike": {
        "label": "Bicycle", "icon": "🚴",
        "speed_city": 14, "speed_highway": 14,
        "base_cost": 0, "cost_per_km": 0,
        "overhead_min": 2, "co2_g_per_km": 0, "comfort": 5,
        "min_km": 0, "max_km": 20, "per_vehicle": False,
    },
    "bus": {
        "label": "Bus", "icon": "🚌",
        "speed_city": 20, "speed_highway": 45,
        "base_cost": 10, "cost_per_km": 1.8,
        "overhead_min": 20, "co2_g_per_km": 90, "comfort": 5,
        "min_km": 2, "max_km": 1200, "per_vehicle": False,
    },
    "train": {
        "label": "Train", "icon": "🚆",
        "speed_city": 30, "speed_highway": 60,
        "base_cost": 20, "cost_per_km": 1.5,
        "overhead_min": 45, "co2_g_per_km": 35, "comfort": 7,
        "min_km": 30, "max_km": 4000, "per_vehicle": False,
    },
    "car": {
        "label": "Car / Cab", "icon": "🚗",
        "speed_city": 25, "speed_highway": 60,
        "base_cost": 60, "cost_per_km": 13,
        "overhead_min": 8, "co2_g_per_km": 170, "comfort": 8,
        "min_km": 1, "max_km": 1500, "per_vehicle": True, "seats": 4,
    },
    "flight": {
        "label": "Flight", "icon": "✈️",
        "speed_city": 700, "speed_highway": 700,
        "base_cost": 1800, "cost_per_km": 4.5,
        "overhead_min": 180, "co2_g_per_km": 150, "comfort": 8,
        "min_km": 300, "max_km": 20000, "per_vehicle": False,
    },
}

# How much each criterion matters for each user priority (each row sums to 1)
PRIORITIES = {
    "balanced": {"label": "Balanced", "cost": 0.30, "time": 0.30, "co2": 0.15, "comfort": 0.25},
    "cheapest": {"label": "Cheapest", "cost": 0.70, "time": 0.10, "co2": 0.10, "comfort": 0.10},
    "fastest":  {"label": "Fastest",  "cost": 0.10, "time": 0.70, "co2": 0.05, "comfort": 0.15},
    "eco":      {"label": "Eco-friendly", "cost": 0.10, "time": 0.10, "co2": 0.70, "comfort": 0.10},
    "comfort":  {"label": "Most comfortable", "cost": 0.10, "time": 0.15, "co2": 0.05, "comfort": 0.70},
}

# Train fares by class: multiplier on the base (Sleeper) fare, plus comfort 1-10
TRAIN_CLASSES = {
    "SL": {"label": "Sleeper",        "fare_multiplier": 1.0, "comfort": 5},
    "3A": {"label": "AC 3-Tier",      "fare_multiplier": 2.6, "comfort": 7},
    "2A": {"label": "AC 2-Tier",      "fare_multiplier": 3.8, "comfort": 8},
    "1A": {"label": "AC First Class", "fare_multiplier": 6.5, "comfort": 9},
}
DEFAULT_TRAIN_CLASS = "3A"

MAX_DISTANCE_KM = 20000
MAX_PASSENGERS = 20


class ComparisonError(ValueError):
    """Raised for invalid user input."""


def format_minutes(total):
    """90 -> '1h 30m', 120 -> '2h', 45 -> '45m'."""
    h, m = divmod(int(round(total)), 60)
    if h and m:
        return f"{h}h {m}m"
    return f"{h}h" if h else f"{m}m"


@dataclass
class TransportOption:
    mode: str
    label: str
    icon: str
    cost: float            
    time_min: int          
    co2_kg: float          
    comfort: int          
    score: float = 0.0     
    badges: list = field(default_factory=list)

    @property
    def time_display(self):
        return format_minutes(self.time_min)

    def as_dict(self):
        return {
            "mode": self.mode, "label": self.label, "icon": self.icon,
            "cost": round(self.cost), "time_min": self.time_min,
            "time_display": self.time_display, "co2_kg": round(self.co2_kg, 2),
            "comfort": self.comfort, "score": round(self.score, 1),
            "badges": self.badges,
        }


@dataclass
class Recommendation:
    best: TransportOption
    reasons: list
    options: list           
    priority: str
    distance_km: float
    passengers: int

    def as_dict(self):
        return {
            "distance_km": self.distance_km, "passengers": self.passengers,
            "priority": self.priority,
            "recommended": self.best.as_dict(), "reasons": self.reasons,
            "options": [o.as_dict() for o in self.options],
        }



def validate_inputs(distance_km, priority="balanced", passengers=1):
    try:
        distance_km = float(distance_km)
    except (TypeError, ValueError):
        raise ComparisonError("Distance must be a number.")
    if math.isnan(distance_km) or math.isinf(distance_km) or distance_km <= 0:
        raise ComparisonError("Distance must be greater than 0 km.")
    if distance_km > MAX_DISTANCE_KM:
        raise ComparisonError(f"Distance cannot exceed {MAX_DISTANCE_KM} km.")
    try:
        passengers = int(passengers)
    except (TypeError, ValueError):
        raise ComparisonError("Passengers must be a whole number.")
    if not 1 <= passengers <= MAX_PASSENGERS:
        raise ComparisonError(f"Passengers must be between 1 and {MAX_PASSENGERS}.")
    if priority not in PRIORITIES:
        raise ComparisonError(f"Unknown priority '{priority}'.")
    return distance_km, priority, passengers



def _make_option(mode, c, distance_km, passengers, cost_multiplier=1.0,
                 comfort=None, label=None):
    """Build one TransportOption from a TRANSPORT_MODES entry."""
    speed = c["speed_city"] if distance_km < CITY_THRESHOLD_KM else c["speed_highway"]
    time_min = round(c["overhead_min"] + distance_km / speed * 60)

    unit_cost = (c["base_cost"] + c["cost_per_km"] * distance_km) * cost_multiplier
    unit_co2 = c["co2_g_per_km"] * distance_km / 1000
    
    units = math.ceil(passengers / c.get("seats", 1)) if c["per_vehicle"] else passengers

    return TransportOption(
        mode=mode, label=label or c["label"], icon=c["icon"],
        cost=unit_cost * units, time_min=time_min,
        co2_kg=unit_co2 * units,
        comfort=c["comfort"] if comfort is None else comfort,
    )


def build_options(distance_km, passengers=1):
    """Return a TransportOption for every mode that is realistic for this distance."""
    return [
        _make_option(mode, c, distance_km, passengers)
        for mode, c in TRANSPORT_MODES.items()
        if c["min_km"] <= distance_km <= c["max_km"]
    ]



def _normalise(value, lo, hi, higher_is_better):
    """Map value to 0..1 where 1 is best. If all options tie, everyone gets 1."""
    if hi == lo:
        return 1.0
    ratio = (value - lo) / (hi - lo)
    return ratio if higher_is_better else 1 - ratio


def score_options(options, priority="balanced"):
    """Fill .score (0-100) and .badges on each option; return sorted best-first."""
    if not options:
        return []
    w = PRIORITIES[priority]
    costs = [o.cost for o in options]
    times = [o.time_min for o in options]
    co2s = [o.co2_kg for o in options]
    comforts = [o.comfort for o in options]

    for o in options:
        s = (
            w["cost"] * _normalise(o.cost, min(costs), max(costs), False)
            + w["time"] * _normalise(o.time_min, min(times), max(times), False)
            + w["co2"] * _normalise(o.co2_kg, min(co2s), max(co2s), False)
            + w["comfort"] * _normalise(o.comfort, min(comforts), max(comforts), True)
        )
        o.score = s * 100

    if len(options) > 1:  
        min(options, key=lambda o: o.cost).badges.append("Cheapest")
        min(options, key=lambda o: o.time_min).badges.append("Fastest")
        min(options, key=lambda o: o.co2_kg).badges.append("Greenest")
        max(options, key=lambda o: o.comfort).badges.append("Most comfortable")

    
    return sorted(options, key=lambda o: (-o.score, o.cost, o.time_min))



def build_reasons(best, options, priority, distance_km):
    reasons = []
    others = [o for o in options if o is not best]
    pr_label = PRIORITIES[priority]["label"].lower()
    reasons.append(
        f"Best overall match for your '{pr_label}' priority "
        f"(score {best.score:.0f}/100)."
    )
    if not others:
        reasons.append(f"It is the only realistic option for {distance_km:g} km.")
        return reasons

    if best.cost == min(o.cost for o in options):
        reasons.append("Lowest total cost of all options.")
    else:
        cheapest = min(others, key=lambda o: o.cost)
        diff = best.cost - cheapest.cost
        reasons.append(f"Costs ₹{diff:,.0f} more than {cheapest.label}, but wins on other factors.")

    if best.time_min == min(o.time_min for o in options):
        reasons.append("Fastest door-to-door, including waiting and boarding time.")
    else:
        slowest = max(others, key=lambda o: o.time_min)
        if best.time_min < slowest.time_min:
            saved = slowest.time_min - best.time_min
            h, m = divmod(saved, 60)
            reasons.append(f"Saves {f'{h}h ' if h else ''}{m}m compared with {slowest.label}.")

    if best.co2_kg == 0:
        reasons.append("Zero carbon emissions.")
    elif best.co2_kg == min(o.co2_kg for o in options):
        reasons.append("Lowest carbon footprint of all options.")
    else:
        worst = max(others, key=lambda o: o.co2_kg)
        if best.co2_kg < worst.co2_kg:
            reasons.append(f"Emits {worst.co2_kg - best.co2_kg:.1f} kg less CO₂ than {worst.label}.")

    if best.comfort >= 8:
        reasons.append("High comfort level for this trip.")
    return reasons



def recommend(distance_km, priority="balanced", passengers=1):
    distance_km, priority, passengers = validate_inputs(distance_km, priority, passengers)
    options = build_options(distance_km, passengers)
    ranked = score_options(options, priority)
    if not ranked:
        raise ComparisonError("No transport options available for this route.")
    best = ranked[0]
    return Recommendation(
        best=best, reasons=build_reasons(best, ranked, priority, distance_km),
        options=ranked, priority=priority,
        distance_km=distance_km, passengers=passengers,
    )



@dataclass
class MetricRow:
    """One line of the side-by-side table."""
    key: str
    label: str
    train: str
    flight: str
    winner: str      
    detail: str      


@dataclass
class TrainFlightComparison:
    distance_km: float
    passengers: int
    priority: str
    train_class: str
    train_class_label: str
    train: TransportOption
    flight: TransportOption
    winner: TransportOption
    reasons: list
    rows: list
    breakdown: list         
    class_options: list     
    extra_cost: float       
    time_saved_min: int     
    cost_per_hour_saved: float   
    train_wins: int
    flight_wins: int

    def as_dict(self):
        return {
            "distance_km": self.distance_km, "passengers": self.passengers,
            "priority": self.priority, "train_class": self.train_class,
            "train": self.train.as_dict(), "flight": self.flight.as_dict(),
            "winner": self.winner.mode, "reasons": self.reasons,
            "rows": [vars(r) for r in self.rows],
            "breakdown": self.breakdown, "class_options": self.class_options,
            "extra_cost_for_flight": round(self.extra_cost),
            "time_saved_by_flight_min": self.time_saved_min,
            "cost_per_hour_saved": (None if self.cost_per_hour_saved is None
                                    else round(self.cost_per_hour_saved)),
            "wins": {"train": self.train_wins, "flight": self.flight_wins},
        }


def _validate_train_class(train_class):
    train_class = (train_class or DEFAULT_TRAIN_CLASS).strip().upper()
    if train_class not in TRAIN_CLASSES:
        raise ComparisonError(f"Unknown train class '{train_class}'.")
    return train_class


def _check_train_flight_range(distance_km):
    t, f = TRANSPORT_MODES["train"], TRANSPORT_MODES["flight"]
    if distance_km < f["min_km"]:
        raise ComparisonError(
            f"Flights are compared only for routes of {f['min_km']} km or more "
            f"(this route is {distance_km:g} km). Use the general transport "
            "comparison for shorter trips."
        )
    if distance_km > t["max_km"]:
        raise ComparisonError(
            f"Train journeys are compared up to {t['max_km']} km "
            f"(this route is {distance_km:g} km)."
        )


def _pick(a, b, lower_is_better=True):
    if a == b:
        return "tie"
    a_better = a < b if lower_is_better else a > b
    return "train" if a_better else "flight"


def _metric_rows(train, flight, extra_cost, time_saved):
    rows = []

    w = _pick(round(train.cost), round(flight.cost))
    cheaper = "train" if w == "train" else "flight"
    rows.append(MetricRow(
        "cost", "Total cost", f"₹{train.cost:,.0f}", f"₹{flight.cost:,.0f}", w,
        "Same price" if w == "tie"
        else f"{cheaper.title()} is ₹{abs(extra_cost):,.0f} cheaper"))

    w = _pick(train.time_min, flight.time_min)
    rows.append(MetricRow(
        "time", "Door-to-door time", train.time_display, flight.time_display, w,
        "Same time" if w == "tie"
        else f"{w.title()} is {format_minutes(abs(time_saved))} faster"))

    w = _pick(round(train.co2_kg, 2), round(flight.co2_kg, 2))
    diff = abs(train.co2_kg - flight.co2_kg)
    rows.append(MetricRow(
        "co2", "CO₂ emissions", f"{train.co2_kg:.1f} kg", f"{flight.co2_kg:.1f} kg", w,
        "Same emissions" if w == "tie" else f"{w.title()} emits {diff:.1f} kg less"))

    w = _pick(train.comfort, flight.comfort, lower_is_better=False)
    rows.append(MetricRow(
        "comfort", "Comfort", f"{train.comfort}/10", f"{flight.comfort}/10", w,
        "Equally comfortable" if w == "tie" else f"{w.title()} is more comfortable"))
    return rows


def _time_breakdown(distance_km, passengers):
    """Split each mode's door-to-door time into 'moving' and 'waiting' parts."""
    items = []
    for mode in ("train", "flight"):
        c = TRANSPORT_MODES[mode]
        speed = c["speed_city"] if distance_km < CITY_THRESHOLD_KM else c["speed_highway"]
        ride = round(distance_km / speed * 60)
        wait = c["overhead_min"]
        items.append({
            "mode": mode, "label": c["label"], "icon": c["icon"],
            "ride_min": ride, "wait_min": wait, "total_min": ride + wait,
            "ride_display": format_minutes(ride), "wait_display": format_minutes(wait),
            "total_display": format_minutes(ride + wait),
            "wait_label": "Airport check-in, security, transfers"
                          if mode == "flight" else "Station transfer and boarding",
        })
    longest = max(i["total_min"] for i in items) or 1
    for i in items:  
        i["ride_pct"] = round(i["ride_min"] / longest * 100, 1)
        i["wait_pct"] = round(i["wait_min"] / longest * 100, 1)
    return items


def _class_options(distance_km, passengers, flight):
    out = []
    t = TRANSPORT_MODES["train"]
    for code, tc in TRAIN_CLASSES.items():
        opt = _make_option("train", t, distance_km, passengers,
                           cost_multiplier=tc["fare_multiplier"],
                           comfort=tc["comfort"], label=tc["label"])
        out.append({
            "code": code, "label": tc["label"], "cost": round(opt.cost),
            "comfort": tc["comfort"],
            "saving_vs_flight": round(flight.cost - opt.cost),
            "difference": abs(round(flight.cost - opt.cost)),
            "cheaper_than_flight": opt.cost < flight.cost,
        })
    return out


def _train_flight_reasons(winner, loser, priority, extra_cost, time_saved, cph):
    pr_label = PRIORITIES[priority]["label"].lower()
    reasons = [f"{winner.label} is the better match for your '{pr_label}' "
               f"priority ({winner.score:.0f} vs {loser.score:.0f} out of 100)."]

    if winner.mode == "flight":
        if time_saved > 0:
            reasons.append(f"Saves {format_minutes(time_saved)} door-to-door, "
                           "even after airport check-in and security time.")
        if extra_cost > 0:
            reasons.append(f"You pay ₹{extra_cost:,.0f} more than the train"
                           + (f" (about ₹{cph:,.0f} for each hour saved)." if cph else "."))
    else:
        if extra_cost > 0:
            reasons.append(f"Costs ₹{extra_cost:,.0f} less than flying.")
        if winner.co2_kg < loser.co2_kg:
            reasons.append(f"Emits {loser.co2_kg - winner.co2_kg:.1f} kg less CO₂ than flying.")
        if time_saved < 0:
            reasons.append(f"Only {format_minutes(-time_saved)} slower than flying "
                           "once airport time is counted.")
        elif time_saved > 0:
            reasons.append(f"Flying would be {format_minutes(time_saved)} faster, "
                           "but at a much higher price.")
    return reasons


def compare_train_vs_flight(distance_km, priority="balanced", passengers=1,
                            train_class=DEFAULT_TRAIN_CLASS):
    """
    Head-to-head comparison of a train journey and a flight for one route.
    Raises ComparisonError for bad input or a route where one of the two
    isn't realistic (flights under 300 km, trains over 4000 km).
    """
    distance_km, priority, passengers = validate_inputs(distance_km, priority, passengers)
    train_class = _validate_train_class(train_class)
    _check_train_flight_range(distance_km)

    tc = TRAIN_CLASSES[train_class]
    train = _make_option("train", TRANSPORT_MODES["train"], distance_km, passengers,
                         cost_multiplier=tc["fare_multiplier"], comfort=tc["comfort"],
                         label=f"Train ({tc['label']})")
    flight = _make_option("flight", TRANSPORT_MODES["flight"], distance_km, passengers,
                          label="Flight (Economy)")

    ranked = score_options([train, flight], priority)
    winner, loser = ranked[0], ranked[1]

    extra_cost = flight.cost - train.cost
    time_saved = train.time_min - flight.time_min
    cph = extra_cost / (time_saved / 60) if time_saved > 0 and extra_cost > 0 else None

    rows = _metric_rows(train, flight, extra_cost, time_saved)
    return TrainFlightComparison(
        distance_km=distance_km, passengers=passengers, priority=priority,
        train_class=train_class, train_class_label=tc["label"],
        train=train, flight=flight, winner=winner,
        reasons=_train_flight_reasons(winner, loser, priority, extra_cost, time_saved, cph),
        rows=rows, breakdown=_time_breakdown(distance_km, passengers),
        class_options=_class_options(distance_km, passengers, flight),
        extra_cost=extra_cost, time_saved_min=time_saved, cost_per_hour_saved=cph,
        train_wins=sum(r.winner == "train" for r in rows),
        flight_wins=sum(r.winner == "flight" for r in rows),
    )
