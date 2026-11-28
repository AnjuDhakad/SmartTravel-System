
import os
import joblib
import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MODEL_PATH = os.path.join(
    BASE_DIR,
    "hotel_price_ml",
    "models",
    "hotel_price_model.pkl"
)

_model = None


def load_model():
    global _model

    if _model is None:
        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError("Hotel price prediction model not found.")

        _model = joblib.load(MODEL_PATH)

    return _model


def predict_hotel_price(data):

    features = [
        "hotel",
        "lead_time",
        "arrival_date_month",
        "arrival_date_week_number",
        "stays_in_weekend_nights",
        "stays_in_week_nights",
        "adults",
        "children",
        "babies",
        "meal",
        "market_segment",
        "distribution_channel",
        "is_repeated_guest",
        "previous_cancellations",
        "previous_bookings_not_canceled",
        "reserved_room_type",
        "deposit_type",
        "customer_type",
        "total_of_special_requests"
    ]

    input_df = pd.DataFrame([data], columns=features)

    model = load_model()

    prediction = model.predict(input_df)

    return round(float(prediction[0]), 2)
