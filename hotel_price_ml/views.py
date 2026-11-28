from django.shortcuts import render

from .predict_price import predict_hotel_price


# Approximate conversion rate.
# Update this value when you want to use a newer EUR to INR rate.
EUR_TO_INR = 90.0

MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def hotel_price_prediction(request):

    context = {
        "months": MONTHS,
        "form_data": {
            "hotel_name": request.GET.get("hotel_name", "").strip()[:150],
            "destination": request.GET.get("destination", "").strip()[:100],
            "hotel_type": request.GET.get("hotel_type", "").strip(),
            "arrival_date_month": "",
            "guests": 1,
            "nights": 1,
            "lead_time": 0,
            "rooms": 1,
        },
    }

    if request.method == "POST":

        try:
            hotel_name = request.POST.get(
                "hotel_name", ""
            ).strip()[:150]

            destination = request.POST.get(
                "destination", ""
            ).strip()[:100]

            hotel_type = request.POST.get(
                "hotel", ""
            ).strip()

            month = request.POST.get(
                "arrival_date_month", ""
            ).strip()

            guests = int(request.POST.get("guests", 1))
            nights = int(request.POST.get("nights", 1))
            lead_time = int(request.POST.get("lead_time", 0))
            rooms = int(request.POST.get("rooms", 1))

            context["form_data"] = {
                "hotel_name": hotel_name,
                "destination": destination,
                "hotel_type": hotel_type,
                "arrival_date_month": month,
                "guests": guests,
                "nights": nights,
                "lead_time": lead_time,
                "rooms": rooms,
            }

            # Validation

            if hotel_type not in ["City Hotel", "Resort Hotel"]:
                raise ValueError("Please select a valid hotel type.")

            if month not in MONTHS:
                raise ValueError("Please select an arrival month.")

            if not 1 <= guests <= 20:
                raise ValueError("Guests must be between 1 and 20.")

            if not 1 <= nights <= 30:
                raise ValueError("Nights must be between 1 and 30.")

            if not 0 <= lead_time <= 365:
                raise ValueError(
                    "Booking lead time must be between 0 and 365 days."
                )

            if hotel_type == "City Hotel":

                if not 1 <= rooms <= 10:
                    raise ValueError(
                        "Number of rooms must be between 1 and 10."
                    )

            else:
                rooms = 1

            # Distribute nights between weekend and weekdays.
            weekend_nights = min(nights, 2)
            weekday_nights = nights - weekend_nights

            # The existing ML model requires 19 features.
            # Some fields are defaults because the simplified form
            # does not ask the user for all model features.

            input_data = {
                "hotel": hotel_type,
                "lead_time": lead_time,
                "arrival_date_month": month,
                "arrival_date_week_number": 1,
                "stays_in_weekend_nights": weekend_nights,
                "stays_in_week_nights": weekday_nights,
                "adults": guests,
                "children": 0,
                "babies": 0,
                "meal": "BB",
                "market_segment": "Online TA",
                "distribution_channel": "TA/TO",
                "is_repeated_guest": 0,
                "previous_cancellations": 0,
                "previous_bookings_not_canceled": 0,
                "reserved_room_type": "A",
                "deposit_type": "No Deposit",
                "customer_type": "Transient",
                "total_of_special_requests": 0,
            }

            # Model prediction in EUR.
            predicted_eur = predict_hotel_price(input_data)

            # Convert to INR.
            price_per_night_inr = predicted_eur * EUR_TO_INR

            # Estimated total.
            total_price = (
                price_per_night_inr
                * nights
                * rooms
            )

            context.update({
                "prediction": round(price_per_night_inr, 2),
                "total_price": round(total_price, 2),
                "total_nights": nights,
                "guests": guests,
                "rooms_used": rooms,
                "currency_rate": EUR_TO_INR,
                "success": True,
            })

        except ValueError as error:
            context["error"] = str(error)

        except FileNotFoundError as error:
            context["error"] = str(error)

        except Exception:
            context["error"] = (
                "Unable to generate prediction. "
                "Please check that the ML model is available."
            )

    return render(request, "predict.html", context)