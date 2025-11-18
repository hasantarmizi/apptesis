import argparse
import os
import sys
import time
from collections import Counter

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import xgboost as xgb
from imblearn.over_sampling import SMOTE
from sklearn.metrics import classification_report, confusion_matrix, accuracy_score, precision_recall_fscore_support
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder

sns.set(style="whitegrid")
plt.rcParams.update({"figure.autolayout": True})


def parse_args():
    p = argparse.ArgumentParser(description="Train XGBoost with SMOTE, show confusion matrix and save model .pkl")
    p.add_argument(
        "--data",
        default=r"D:/2. S-2 UNY/TESIS/2. DATA DAN SISTEM/DATASET/DATASET RIASEC DAN NILAI RAPOR.csv",
        help="Path to input CSV dataset"
    )
    p.add_argument(
        "--model-output",
        default=r"C:\Users\Hasan Tarmizi\apptesis\app\utils\model_rekomendasi_xgb.pkl",
        help="Full path to save trained model (.pkl). Parent folder will be created if it does not exist."
    )
    p.add_argument("--test-size", type=float, default=0.2, help="Test set proportion (default 0.2)")
    p.add_argument("--random-state", type=int, default=42, help="Random state for reproducibility")
    p.add_argument("--n-estimators", type=int, default=100, help="Number of boosting rounds/trees (default 100)")
    p.add_argument("--max-depth", type=int, default=5, help="Max depth of trees (default 5)")
    p.add_argument("--learning-rate", type=float, default=0.1, help="Learning rate (eta) (default 0.1)")
    p.add_argument("--sampling-strategy", default="auto",
                   help="SMOTE sampling_strategy (default 'auto'). Use 'auto' or 'to_max' to upsample all classes to majority count")
    return p.parse_args()


def plot_confusion_matrix_display(cm, classes, title="Confusion Matrix (XGBoost)"):
    # normalize for background shading but annotate counts
    with np.errstate(all="ignore"):
        cmn = cm.astype("float") / cm.sum(axis=1)[:, None]

    plt.figure(figsize=(6, 5))
    ax = sns.heatmap(
        cmn,
        annot=cm,
        fmt='d',
        cmap='Blues',
        cbar=True,
        cbar_kws={'label': 'Count'},
        xticklabels=classes,
        yticklabels=classes,
        linewidths=0.8,
        linecolor='white',
        square=True,
        annot_kws={"size": 12, "weight": "bold"}
    )

    cm_max = int(cm.max()) if cm.size > 0 else 0
    for text in ax.texts:
        try:
            val = int(text.get_text())
        except Exception:
            try:
                val = int(round(float(text.get_text())))
            except Exception:
                val = 0
        if cm_max > 0 and val > cm_max * 0.5:
            text.set_color("white")
        else:
            text.set_color("black")

    ax.set_xlabel("Prediksi")
    ax.set_ylabel("Aktual")
    ax.set_title(title)
    plt.tight_layout()
    plt.show()
    plt.close()


def ensure_dir(path):
    """Create directory if it doesn't exist."""
    os.makedirs(path, exist_ok=True)


def main():
    args = parse_args()

    data_path = args.data
    model_output_path = args.model_output

    # Adjust these to match your CSV
    features = ['R', 'I', 'A', 'S', 'E', 'C', 'BIOLOGI', 'FISIKA', 'KIMIA', 'MATEMATIKA', 'EKONOMI', 'SOSIOLOGI']
    paket_cols = ['Paket 1', 'Paket 2', 'Paket 3']

    # ----- load data -----
    try:
        df = pd.read_csv(data_path)
    except Exception as e:
        print("Gagal membaca CSV:", e, file=sys.stderr)
        sys.exit(1)

    # validate columns
    missing = [c for c in features + paket_cols if c not in df.columns]
    if missing:
        print("Kolom tidak ditemukan di CSV:", missing, file=sys.stderr)
        print("Kolom tersedia:", df.columns.tolist(), file=sys.stderr)
        sys.exit(1)

    # select features and target
    X = df[features].copy()
    # convert to numeric where possible and handle missing values
    X = X.apply(pd.to_numeric, errors='coerce')
    if X.isna().any().any():
        print("Peringatan: terdapat missing value pada fitur. Mengisi dengan median kolom.", file=sys.stderr)
        X = X.fillna(X.median())

    # derive label from paket columns (highest score wins)
    y_raw = df[paket_cols].idxmax(axis=1)  # string labels like 'Paket 1'

    # ----- LabelEncoder fit on whole labels to ensure consistent mapping -----
    le = LabelEncoder()
    le.fit(y_raw)
    classes = list(le.classes_)

    # ----- split -----
    X_train, X_test, y_train, y_test = train_test_split(
        X, y_raw, test_size=args.test_size, random_state=args.random_state, stratify=y_raw
    )

    # ----- SMOTE on training set (with checks) -----
    paket_count = Counter(y_train)
    print("Distribusi sebelum SMOTE (train):", paket_count)

    min_count = min(paket_count.values())
    if min_count < 2:
        print("Peringatan: ada kelas dengan < 2 sampel di training. SMOTE mungkin gagal.", file=sys.stderr)

    if args.sampling_strategy == "to_max":
        max_count = max(paket_count.values())
        sampling_strategy = {label: max_count for label in paket_count}
    else:
        sampling_strategy = "auto"

    smote = SMOTE(random_state=args.random_state, sampling_strategy=sampling_strategy)
    try:
        X_train_res, y_train_res = smote.fit_resample(X_train, y_train)
        # convert back to DataFrame with original column names (SMOTE returns numpy arrays)
        X_train_res = pd.DataFrame(X_train_res, columns=X.columns)
    except Exception as e:
        print("SMOTE gagal:", e, file=sys.stderr)
        if args.sampling_strategy == "to_max":
            print("Mencoba fallback sampling_strategy='auto'...", file=sys.stderr)
            try:
                smote = SMOTE(random_state=args.random_state, sampling_strategy="auto")
                X_train_res, y_train_res = smote.fit_resample(X_train, y_train)
                X_train_res = pd.DataFrame(X_train_res, columns=X.columns)
            except Exception as e2:
                print("Fallback SMOTE gagal:", e2, file=sys.stderr)
                print("Melanjutkan tanpa SMOTE (menggunakan data training asli).", file=sys.stderr)
                X_train_res, y_train_res = X_train, y_train
        else:
            print("Melanjutkan tanpa SMOTE (menggunakan data training asli).", file=sys.stderr)
            X_train_res, y_train_res = X_train, y_train

    print("Distribusi setelah SMOTE / final (train):", Counter(y_train_res))

    # ----- encode labels for training -----
    y_train_enc = le.transform(y_train_res)
    y_test_enc = le.transform(y_test)  # available if needed

    # ----- train XGBoost -----
    xgb_clf = xgb.XGBClassifier(
        n_estimators=args.n_estimators,
        max_depth=args.max_depth,
        learning_rate=args.learning_rate,
        use_label_encoder=False,  # recommended for modern xgboost versions
        eval_metric='mlogloss',
        n_jobs=-1,
        random_state=args.random_state
    )

    t0 = time.time()
    xgb_clf.fit(X_train_res, y_train_enc)
    t1 = time.time()

    # ----- predict & evaluate -----
    # ensure X_test has same columns/order as features
    X_test_ordered = X_test[features]
    y_pred_enc = xgb_clf.predict(X_test_ordered)
    y_pred = le.inverse_transform(y_pred_enc)

    cm = confusion_matrix(y_test, y_pred, labels=classes)
    print("=== Confusion Matrix ===")
    print(cm)
    print("\n=== Classification Report ===")
    print(classification_report(y_test, y_pred, digits=4))
    print("\n=== Accuracy ===")
    print(f'Accuracy: {accuracy_score(y_test, y_pred):.4f}')

    # ----- display confusion matrix only -----
    plot_confusion_matrix_display(cm, classes, title="Confusion Matrix (XGBoost)")

    # ----- save model artifact (model, label encoder, features) as .pkl -----
    try:
        # Ensure parent folder exists (create if necessary)
        parent_dir = os.path.dirname(model_output_path)
        if parent_dir:
            ensure_dir(parent_dir)
        model_artifact = {"model": xgb_clf, "label_encoder": le, "features": features}
        joblib.dump(model_artifact, model_output_path)
        print("Model XGBoost dan metadata disimpan:", os.path.abspath(model_output_path))
    except Exception as e:
        print("Gagal menyimpan model:", e, file=sys.stderr)

    print(f"Waktu training (s): {t1 - t0:.1f}")


if __name__ == "__main__":
    main()