"""
Train and evaluate LightGBM + TreeSHAP fraud risk model on Kaggle CC0 Vehicle Claim Fraud dataset.
Produces:
  - models/fraud_lgbm.joblib
  - results/fraud_ml_metrics.json
  - results/plots/fraud_confusion_matrix.png
  - results/plots/fraud_roc_pr.png
  - results/plots/fraud_shap_importance.png
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import joblib
import lightgbm as lgb
import matplotlib
import numpy as np
import pandas as pd
import seaborn as sns
import shap
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import train_test_split

matplotlib.use("Agg")
import matplotlib.pyplot as plt


REPO_ROOT = Path(__file__).resolve().parents[2]
FRAUD_DIR = REPO_ROOT / "data" / "kaggle_fraud"
MODELS_DIR = REPO_ROOT / "models"
RESULTS_DIR = REPO_ROOT / "results"
PLOTS_DIR = RESULTS_DIR / "plots"


def load_fraud_csv() -> pd.DataFrame:
    csvs = list(FRAUD_DIR.glob("*.csv"))
    if not csvs:
        raise FileNotFoundError(
            f"No CSV found in {FRAUD_DIR}. Run backend/training/download_datasets.py --only fraud first."
        )
    df = pd.read_csv(csvs[0])
    print(f"Loaded {csvs[0].name}: {df.shape[0]} rows, {df.shape[1]} columns")
    return df


def train_and_evaluate() -> dict[str, Any]:
    t0 = time.perf_counter()
    df = load_fraud_csv()

    target_col = "FraudFound_P"
    if target_col not in df.columns:
        raise ValueError(f"Expected target column '{target_col}', found {list(df.columns)}")

    # Drop pure identifier column if present to avoid leakage
    drop_cols = [c for c in ["PolicyNumber", "RepNumber", target_col] if c in df.columns]
    feature_cols = [c for c in df.columns if c not in drop_cols]

    X = df[feature_cols].copy()
    y = df[target_col].astype(int).values

    # Encode categorical columns deterministically
    encoders: dict[str, dict[str, int]] = {}
    defaults: dict[str, Any] = {}
    for col in feature_cols:
        if X[col].dtype == object or str(X[col].dtype) == "category" or str(X[col].dtype) == "str":
            vals = X[col].fillna("UNKNOWN").astype(str)
            defaults[col] = vals.mode().iloc[0] if len(vals) else "UNKNOWN"
            uniq = sorted(vals.unique())
            mapping = {v: i for i, v in enumerate(uniq)}
            encoders[col] = mapping
            X[col] = vals.map(mapping).astype(int)
        else:
            med = float(X[col].median())
            defaults[col] = med
            X[col] = X[col].fillna(med).astype(float)

    # Strict 70 / 15 / 15 stratified split (zero test leakage!)
    X_train_val, X_test, y_train_val, y_test = train_test_split(
        X, y, test_size=0.15, random_state=42, stratify=y
    )
    X_train, X_val, y_train, y_val = train_test_split(
        X_train_val, y_train_val, test_size=0.1765, random_state=42, stratify=y_train_val
    )

    pos_rate = float(np.mean(y_train))
    scale_pos = float((1.0 - pos_rate) / max(pos_rate, 1e-6))
    print(
        f"Splits -> train={len(X_train)}, val={len(X_val)}, test={len(X_test)} "
        f"(fraud rate={pos_rate:.2%}, scale_pos_weight={scale_pos:.1f})"
    )

    model = lgb.LGBMClassifier(
        n_estimators=600,
        learning_rate=0.03,
        num_leaves=31,
        max_depth=6,
        colsample_bytree=0.8,
        subsample=0.8,
        subsample_freq=1,
        scale_pos_weight=scale_pos,
        min_child_samples=25,
        reg_alpha=0.5,
        reg_lambda=1.0,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    model.fit(
        X_train,
        y_train,
        eval_set=[(X_val, y_val)],
        eval_metric="auc",
        callbacks=[lgb.early_stopping(stopping_rounds=50, verbose=False)],
    )

    # Optimize review threshold strictly on VALIDATION set (never on test!)
    # Use F1-optimal threshold across full probability range (calibrated for SIU human-review triage)
    val_probs = model.predict_proba(X_val)[:, 1]
    best_thresh = 0.50
    best_f1 = -1.0
    for th in np.linspace(0.05, 0.90, 171):
        f1_v = f1_score(y_val, (val_probs >= th).astype(int), zero_division=0)
        if f1_v > best_f1:
            best_f1 = f1_v
            best_thresh = float(th)

    # Final unseen TEST evaluation
    test_probs = model.predict_proba(X_test)[:, 1]
    test_preds = (test_probs >= best_thresh).astype(int)

    roc_auc = float(roc_auc_score(y_test, test_probs))
    pr_auc = float(average_precision_score(y_test, test_probs))
    prec = float(precision_score(y_test, test_preds, zero_division=0))
    rec = float(recall_score(y_test, test_preds, zero_division=0))
    f1 = float(f1_score(y_test, test_preds, zero_division=0))
    cm = confusion_matrix(y_test, test_preds)
    tn, fp, fn, tp = [int(v) for v in cm.ravel()]

    # Global TreeSHAP feature importance on test sample
    shap_sample = X_test.iloc[: min(600, len(X_test))]
    explainer = shap.TreeExplainer(model)
    sv_raw = explainer.shap_values(shap_sample)
    if isinstance(sv_raw, list):
        sv = np.asarray(sv_raw[1])
    elif np.ndim(sv_raw) == 3:
        sv = np.asarray(sv_raw[:, :, 1])
    else:
        sv = np.asarray(sv_raw)
    mean_abs_shap = np.mean(np.abs(sv), axis=0)
    top_features = sorted(
        [{"feature": feature_cols[i], "mean_abs_shap": round(float(mean_abs_shap[i]), 4)} for i in range(len(feature_cols))],
        key=lambda x: x["mean_abs_shap"],
        reverse=True,
    )[:12]

    # Collect qualitative TP, FP, FN examples from unseen test set
    raw_test_df = df.loc[X_test.index].copy()
    raw_test_df["pred_prob"] = test_probs
    raw_test_df["pred_label"] = test_preds

    def _extract_examples(subset: pd.DataFrame, k: int = 3) -> list[dict[str, Any]]:
        cols_keep = [
            c for c in ["Month", "Make", "AccidentArea", "Fault", "PolicyType", "VehiclePrice",
                        "Deductible", "AgeOfPolicyHolder", "BasePolicy", "FraudFound_P", "pred_prob"]
            if c in subset.columns
        ]
        out = []
        for _, r in subset.head(k).iterrows():
            d = {c: (round(float(r[c]), 4) if c == "pred_prob" else r[c]) for c in cols_keep}
            out.append(d)
        return out

    tp_ex = _extract_examples(raw_test_df[(raw_test_df[target_col] == 1) & (raw_test_df["pred_label"] == 1)].sort_values("pred_prob", ascending=False))
    fp_ex = _extract_examples(raw_test_df[(raw_test_df[target_col] == 0) & (raw_test_df["pred_label"] == 1)].sort_values("pred_prob", ascending=False))
    fn_ex = _extract_examples(raw_test_df[(raw_test_df[target_col] == 1) & (raw_test_df["pred_label"] == 0)].sort_values("pred_prob", ascending=True))

    # Save model bundle
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)

    bundle = {
        "model": model,
        "feature_columns": feature_cols,
        "encoders": encoders,
        "defaults": defaults,
        "threshold": round(best_thresh, 3),
        "dataset": "kaggle:shivamb/vehicle-claim-fraud-detection (CC0)",
    }
    joblib.dump(bundle, MODELS_DIR / "fraud_lgbm.joblib")

    # Generate clean publication charts
    plt.style.use("seaborn-v0_8-whitegrid")

    # 1) Confusion Matrix
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Blues",
        xticklabels=["Predicted Normal", "Predicted Fraud Review"],
        yticklabels=["Actual Normal", "Actual Fraud"],
        ax=ax,
    )
    ax.set_title(f"LightGBM Fraud Review Confusion Matrix (Test n={len(y_test)}, th={best_thresh:.2f})")
    plt.tight_layout()
    fig.savefig(PLOTS_DIR / "fraud_confusion_matrix.png", dpi=180)
    plt.close(fig)

    # 2) ROC & PR Curves
    fpr, tpr, _ = roc_curve(y_test, test_probs)
    pr_p, pr_r, _ = precision_recall_curve(y_test, test_probs)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.3))
    axes[0].plot(fpr, tpr, color="#1d4ed8", lw=2, label=f"LightGBM (ROC-AUC = {roc_auc:.3f})")
    axes[0].plot([0, 1], [0, 1], "k--", lw=1)
    axes[0].set_title("ROC Curve (Unseen Holdout Test)")
    axes[0].set_xlabel("False Positive Rate")
    axes[0].set_ylabel("True Positive Rate")
    axes[0].legend(loc="lower right")

    axes[1].plot(pr_r, pr_p, color="#dc2626", lw=2, label=f"LightGBM (PR-AUC = {pr_auc:.3f})")
    axes[1].axhline(float(np.mean(y_test)), color="gray", linestyle="--", label=f"Baseline ({np.mean(y_test):.2%})")
    axes[1].set_title("Precision-Recall Curve (Imbalanced Fraud)")
    axes[1].set_xlabel("Recall")
    axes[1].set_ylabel("Precision")
    axes[1].legend(loc="upper right")
    plt.tight_layout()
    fig.savefig(PLOTS_DIR / "fraud_roc_pr.png", dpi=180)
    plt.close(fig)

    # 3) Top SHAP Feature Importance
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    tf_rev = list(reversed(top_features[:10]))
    ax.barh([x["feature"] for x in tf_rev], [x["mean_abs_shap"] for x in tf_rev], color="#0f766e")
    ax.set_xlabel("Mean |SHAP value| (log-odds impact on fraud review risk)")
    ax.set_title("Top 10 Fraud Risk Drivers (TreeSHAP — Holdout Test)")
    plt.tight_layout()
    fig.savefig(PLOTS_DIR / "fraud_shap_importance.png", dpi=180)
    plt.close(fig)

    # Score distribution buckets for Ops Dashboard
    hist_counts, hist_edges = np.histogram(test_probs, bins=10, range=(0.0, 1.0))
    score_dist = [
        {"bin": f"{hist_edges[i]:.1f}-{hist_edges[i+1]:.1f}", "count": int(hist_counts[i])}
        for i in range(len(hist_counts))
    ]

    metrics = {
        "dataset": "Vehicle Insurance Claim Fraud Detection (Kaggle CC0)",
        "license": "CC0",
        "total_rows": int(len(df)),
        "fraud_prevalence": round(float(np.mean(y)), 4),
        "splits": {"train": int(len(X_train)), "val": int(len(X_val)), "test": int(len(X_test))},
        "optimal_val_threshold": round(best_thresh, 3),
        "test_metrics": {
            "roc_auc": round(roc_auc, 4),
            "pr_auc": round(pr_auc, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1_score": round(f1, 4),
            "flag_rate_human_review": round(float(np.mean(test_preds)), 4),
        },
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "top_shap_features": top_features,
        "score_distribution": score_dist,
        "examples": {
            "true_positives": tp_ex,
            "false_positives": fp_ex,
            "false_negatives": fn_ex,
        },
        "training_time_sec": round(time.perf_counter() - t0, 2),
    }

    (RESULTS_DIR / "fraud_ml_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"\nSaved models/fraud_lgbm.joblib & results/fraud_ml_metrics.json in {metrics['training_time_sec']}s")
    print(json.dumps(metrics["test_metrics"], indent=2))
    print(f"Confusion Matrix: TN={tn}, FP={fp}, FN={fn}, TP={tp}")
    return metrics


if __name__ == "__main__":
    train_and_evaluate()
