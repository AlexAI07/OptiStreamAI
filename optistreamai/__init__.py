"""OptiStreamAI engine: data-quality, anomaly detection, incident correlation,
and QA feedback for video-streaming telemetry.

Pure-Python analytics package (no UI). Uses pandas, statsmodels (ARIMA), and
scikit-learn (IsolationForest). The Streamlit app in the project root consumes
this package.
"""

__all__ = [
    "models",
    "streams",
    "anomaly_profiles",
    "generators",
    "validation",
    "detection",
    "correlation",
    "feedback",
    "metrics",
    "pipeline",
]

__version__ = "0.1.0"
