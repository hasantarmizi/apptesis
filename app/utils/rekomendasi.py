import os
import joblib
import numpy as np

MODEL_PATH = os.path.join(os.path.dirname(__file__), 'model_rekomendasi_rf.pkl')
model = joblib.load(MODEL_PATH)

def prediksi_paket(X_input):
    X_input = np.array(X_input).reshape(1, -1)
    y_pred = model.predict(X_input)
    y_proba = model.predict_proba(X_input)
    return y_pred[0], y_proba[0]