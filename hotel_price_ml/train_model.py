
import os
import pandas as pd
import numpy as np
import joblib
import matplotlib.pyplot as plt
import seaborn as sns

from sklearn.model_selection import train_test_split
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.ensemble import RandomForestRegressor, ExtraTreesRegressor
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)

# ==========================================
# 1. PROJECT PATHS
# ==========================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATASET_PATH = os.path.join(
    BASE_DIR, "dataset", "hotel_bookings.csv"
)

MODEL_DIR = os.path.join(BASE_DIR, "models")
MODEL_PATH = os.path.join(MODEL_DIR, "hotel_price_model.pkl")

GRAPH_DIR = os.path.join(BASE_DIR, "graphs")

os.makedirs(MODEL_DIR, exist_ok=True)
os.makedirs(GRAPH_DIR, exist_ok=True)

sns.set_theme(style="whitegrid")

# ==========================================
# 2. LOAD DATASET
# ==========================================

print("\nLoading dataset...")

df = pd.read_csv(DATASET_PATH)

print("Original Dataset Shape:", df.shape)

# ==========================================
# 3. DATA CLEANING
# ==========================================

features = [
    "hotel", "lead_time", "arrival_date_month",
    "arrival_date_week_number", "stays_in_weekend_nights",
    "stays_in_week_nights", "adults", "children", "babies",
    "meal", "market_segment", "distribution_channel",
    "is_repeated_guest", "previous_cancellations",
    "previous_bookings_not_canceled", "reserved_room_type",
    "deposit_type", "customer_type", "total_of_special_requests"
]

target = "adr"

df = df[features + [target]].copy()

df = df.replace([np.inf, -np.inf], np.nan)

df = df.dropna(subset=[target])

df = df[df[target] > 0]

upper_limit = df[target].quantile(0.995)

df = df[df[target] <= upper_limit]

print("\nCleaned Dataset Shape:", df.shape)

# ==========================================
# 4. FEATURE SELECTION
# ==========================================

X = df[features]
y = df[target]

categorical_features = X.select_dtypes(
    include=["object", "str"]
).columns.tolist()

numerical_features = X.select_dtypes(
    include=["number"]
).columns.tolist()

print("\nCategorical Features:", categorical_features)
print("\nNumerical Features:", numerical_features)

# ==========================================
# 5. DATA PREPROCESSING
# ==========================================

numerical_transformer = Pipeline(steps=[
    ("imputer", SimpleImputer(strategy="median"))
])

categorical_transformer = Pipeline(steps=[
    ("imputer", SimpleImputer(strategy="most_frequent")),
    ("encoder", OneHotEncoder(handle_unknown="ignore"))
])

preprocessor = ColumnTransformer(transformers=[
    ("num", numerical_transformer, numerical_features),
    ("cat", categorical_transformer, categorical_features)
])

# ==========================================
# 6. TRAIN TEST SPLIT
# ==========================================

X_train, X_test, y_train, y_test = train_test_split(
    X, y,
    test_size=0.20,
    random_state=42
)

print("\nTraining Records:", len(X_train))
print("Testing Records:", len(X_test))

# ==========================================
# 7. MODEL DEFINITIONS
# ==========================================

models = {
    "Random Forest": RandomForestRegressor(
        n_estimators=200,
        max_depth=None,
        min_samples_split=4,
        min_samples_leaf=2,
        max_features=0.8,
        random_state=42,
        n_jobs=-1
    ),

    "Extra Trees": ExtraTreesRegressor(
        n_estimators=300,
        max_depth=None,
        min_samples_split=4,
        min_samples_leaf=2,
        max_features=0.8,
        random_state=42,
        n_jobs=-1
    )
}

# ==========================================
# 8. MODEL TRAINING AND EVALUATION
# ==========================================

best_score = float("-inf")
best_model = None
best_name = ""

for name, regressor in models.items():

    print(f"\nTraining {name}...")
    print("Please wait...")

    pipeline = Pipeline(steps=[
        ("preprocessor", preprocessor),
        ("model", regressor)
    ])

    pipeline.fit(X_train, y_train)

    predictions = pipeline.predict(X_test)

    mae = mean_absolute_error(y_test, predictions)
    mse = mean_squared_error(y_test, predictions)
    rmse = np.sqrt(mse)
    r2 = r2_score(y_test, predictions)

    print(f"\n{name} Results")
    print("----------------------------")
    print(f"MAE: {mae:.4f}")
    print(f"MSE: {mse:.4f}")
    print(f"RMSE: {rmse:.4f}")
    print(f"R2 Score: {r2:.4f}")
    print(f"R2 Percentage: {r2 * 100:.2f}%")

    if r2 > best_score:

        best_score = r2
        best_model = pipeline
        best_name = name

# ==========================================
# 9. FINAL BEST MODEL
# ==========================================

print("\n========== BEST MODEL ==========")

print("Best Algorithm:", best_name)
print(f"Best R2 Score: {best_score * 100:.2f}%")

# Final predictions
y_pred = best_model.predict(X_test)

final_mae = mean_absolute_error(y_test, y_pred)
final_mse = mean_squared_error(y_test, y_pred)
final_rmse = np.sqrt(final_mse)
final_r2 = r2_score(y_test, y_pred)

print("\nFINAL MODEL EVALUATION")
print("----------------------------")
print(f"R2 Score: {final_r2:.4f}")
print(f"R2 Percentage: {final_r2 * 100:.2f}%")
print(f"MAE: {final_mae:.4f}")
print(f"MSE: {final_mse:.4f}")
print(f"RMSE: {final_rmse:.4f}")

# ==========================================
# 10. SAVE FINAL MODEL
# ==========================================

joblib.dump(best_model, MODEL_PATH)

print("\nBest Model Saved Successfully!")
print("Model Location:", MODEL_PATH)

# ==========================================
# 11. GRAPH 1: ACTUAL VS PREDICTED
# ==========================================

plt.figure(figsize=(9, 6))

plt.scatter(
    y_test,
    y_pred,
    alpha=0.35
)

min_value = min(y_test.min(), y_pred.min())
max_value = max(y_test.max(), y_pred.max())

plt.plot(
    [min_value, max_value],
    [min_value, max_value],
    linestyle="--"
)

plt.title("Actual vs Predicted Hotel Prices")
plt.xlabel("Actual ADR")
plt.ylabel("Predicted ADR")

plt.tight_layout()

plt.savefig(
    os.path.join(GRAPH_DIR, "actual_vs_predicted.png"),
    dpi=300
)

plt.close()

# ==========================================
# 12. GRAPH 2: RESIDUAL DISTRIBUTION
# ==========================================

residuals = y_test - y_pred

plt.figure(figsize=(9, 6))

sns.histplot(
    residuals,
    bins=50,
    kde=True
)

plt.axvline(0, linestyle="--")

plt.title("Residual Distribution")
plt.xlabel("Prediction Error")
plt.ylabel("Frequency")

plt.tight_layout()

plt.savefig(
    os.path.join(GRAPH_DIR, "residual_distribution.png"),
    dpi=300
)

plt.close()

# ==========================================
# 13. GRAPH 3: FEATURE IMPORTANCE
# ==========================================

try:

    fitted_preprocessor = best_model.named_steps["preprocessor"]
    fitted_regressor = best_model.named_steps["model"]

    feature_names = fitted_preprocessor.get_feature_names_out()

    importances = fitted_regressor.feature_importances_

    importance_df = pd.DataFrame({
        "Feature": feature_names,
        "Importance": importances
    })

    importance_df = importance_df.sort_values(
        by="Importance",
        ascending=False
    ).head(20)

    plt.figure(figsize=(11, 8))

    sns.barplot(
        data=importance_df,
        x="Importance",
        y="Feature"
    )

    plt.title("Top 20 Feature Importances")
    plt.xlabel("Importance Score")
    plt.ylabel("Features")

    plt.tight_layout()

    plt.savefig(
        os.path.join(GRAPH_DIR, "feature_importance.png"),
        dpi=300
    )

    plt.close()

    print("\nFeature Importance Graph Generated!")

except Exception as e:

    print("\nFeature Importance Graph Error:", e)

# ==========================================
# 14. EDA GRAPH 1: ADR DISTRIBUTION
# ==========================================

plt.figure(figsize=(9, 6))

sns.histplot(
    df["adr"],
    bins=50,
    kde=True
)

plt.title("ADR Distribution")
plt.xlabel("Average Daily Rate (ADR)")
plt.ylabel("Frequency")

plt.tight_layout()

plt.savefig(
    os.path.join(GRAPH_DIR, "adr_distribution.png"),
    dpi=300
)

plt.close()

# ==========================================
# 15. EDA GRAPH 2: HOTEL TYPE VS ADR
# ==========================================

plt.figure(figsize=(9, 6))

sns.boxplot(
    data=df,
    x="hotel",
    y="adr"
)

plt.title("Hotel Type vs ADR")
plt.xlabel("Hotel Type")
plt.ylabel("Average Daily Rate")

plt.tight_layout()

plt.savefig(
    os.path.join(GRAPH_DIR, "hotel_type_vs_adr.png"),
    dpi=300
)

plt.close()

# ==========================================
# 16. EDA GRAPH 3: MONTHLY ADR
# ==========================================

month_order = [
    "January", "February", "March", "April",
    "May", "June", "July", "August",
    "September", "October", "November", "December"
]

monthly_adr = (
    df.groupby("arrival_date_month")["adr"]
    .mean()
    .reindex(month_order)
)

plt.figure(figsize=(12, 6))

sns.barplot(
    x=monthly_adr.index,
    y=monthly_adr.values
)

plt.title("Average ADR by Month")
plt.xlabel("Month")
plt.ylabel("Average ADR")

plt.xticks(rotation=45)

plt.tight_layout()

plt.savefig(
    os.path.join(GRAPH_DIR, "monthly_adr.png"),
    dpi=300
)

plt.close()

# ==========================================
# 17. SAVE FINAL EVALUATION REPORT
# ==========================================

report = pd.DataFrame({
    "Metric": [
        "Algorithm",
        "Training Records",
        "Testing Records",
        "R2 Score",
        "R2 Percentage",
        "MAE",
        "MSE",
        "RMSE"
    ],

    "Value": [
        best_name,
        len(X_train),
        len(X_test),
        final_r2,
        final_r2 * 100,
        final_mae,
        final_mse,
        final_rmse
    ]
})

report.to_csv(
    os.path.join(BASE_DIR, "model_evaluation_report.csv"),
    index=False
)

print("\n================================")
print("ALL TASKS COMPLETED SUCCESSFULLY!")
print("================================")

print("\nGenerated Graphs:")

for file in os.listdir(GRAPH_DIR):
    print(file)

print("\nEvaluation Report Saved!")
print("Model Training Completed!")
