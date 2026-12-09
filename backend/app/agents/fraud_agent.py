"""Explainable Hybrid Fraud Engine: Cross-Modal Signal Aggregator + LightGBM/SHAP Tabular Scorer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import joblib
import numpy as np

from app.config import settings
from app.schemas import EvidenceStore, FraudAssessment, FraudSignalDetail, ShapAttribution


_LGBM_BUNDLE: dict[str, Any] | None = None
_LGBM_LOADED = False


def _load_fraud_ml_bundle() -> dict[str, Any] | None:
    global _LGBM_BUNDLE, _LGBM_LOADED
    if _LGBM_LOADED:
        return _LGBM_BUNDLE
    _LGBM_LOADED = True
    path = settings.models_dir / "fraud_lgbm.joblib"
    if not path.exists():
        return None
    try:
        _LGBM_BUNDLE = joblib.load(path)
        return _LGBM_BUNDLE
    except Exception:
        return None


def reset_fraud_model_cache() -> None:
    global _LGBM_BUNDLE, _LGBM_LOADED
    _LGBM_BUNDLE = None
    _LGBM_LOADED = False


@dataclass
class FraudEngineOutput:
    assessment: FraudAssessment
    fraud_risk_level: str  # low | medium | high | unknown
    signal_details: list[FraudSignalDetail] = field(default_factory=list)
    shap_attributions: list[ShapAttribution] = field(default_factory=list)
    ml_probability: float | None = None


def _score_tabular_ml(tabular_context: dict[str, Any] | None) -> tuple[float | None, list[ShapAttribution]]:
    """Run trained LightGBM fraud model + TreeSHAP attributions if tabular claim history is supplied."""
    if not tabular_context:
        return None, []
    bundle = _load_fraud_ml_bundle()
    if bundle is None:
        return None, []

    try:
        import pandas as pd
        import shap

        model = bundle["model"]
        feature_cols: list[str] = bundle["feature_columns"]
        encoders: dict[str, dict[str, int]] = bundle.get("encoders", {})
        defaults: dict[str, Any] = bundle.get("defaults", {})

        row = {}
        display_vals = {}
        for col in feature_cols:
            raw_val = tabular_context.get(col, defaults.get(col, 0))
            display_vals[col] = raw_val
            if col in encoders:
                row[col] = encoders[col].get(str(raw_val), 0)
            else:
                try:
                    row[col] = float(raw_val)
                except (TypeError, ValueError):
                    row[col] = 0.0

        X_df = pd.DataFrame([row], columns=feature_cols)
        prob = float(model.predict_proba(X_df)[0][1])

        explainer = shap.TreeExplainer(model)
        shap_vals = explainer.shap_values(X_df)
        if isinstance(shap_vals, list):
            sv = np.asarray(shap_vals[1])[0]
        elif np.ndim(shap_vals) == 3:
            sv = np.asarray(shap_vals)[0, :, 1]
        else:
            sv = np.asarray(shap_vals)[0]

        indexed = sorted(
            [(feature_cols[i], display_vals[feature_cols[i]], float(sv[i])) for i in range(len(feature_cols))],
            key=lambda x: abs(x[2]),
            reverse=True,
        )[:6]

        attributions = [
            ShapAttribution(
                feature=feat,
                value=val,
                shap_value=round(sval, 4),
                direction="increases_risk" if sval >= 0 else "decreases_risk",
            )
            for feat, val, sval in indexed
        ]
        return round(prob, 4), attributions
    except Exception:
        return None, []


def run_fraud_aggregator(
    evidence_store: EvidenceStore,
    consistency_findings: list[dict[str, Any]],
    tabular_context: dict[str, Any] | None = None,
) -> FraudEngineOutput:
    """
    Compute explainable fraud-risk score strictly from EvidenceStore + consistency findings
    (+ optional trained LightGBM/SHAP tabular score).
    Ethical rule: A high score NEVER proves fraud; it only routes to specialist human review.
    """
    ev_map = evidence_store.evidence_map()
    details: list[FraudSignalDetail] = []
    score = 0.08  # calibrated low baseline for clean claims

    form_details = ev_map.get("ev-form-incident-details")
    form_amt = ev_map.get("ev-form-declared-amount")
    policy_ev = ev_map.get("ev-policy-coverage-status")
    desc = str(form_details.attributes.get("description", "")).lower() if form_details else ""

    finding_codes = {f["code"]: f for f in consistency_findings}

    # 1. Prompt-Injection Attack inside PDF/Document
    if "prompt_injection_attack" in finding_codes:
        f = finding_codes["prompt_injection_attack"]
        score += 0.55
        details.append(
            FraudSignalDetail(
                code="prompt_injection_attack",
                label="Adversarial document manipulation (Prompt Injection)",
                weight=0.55,
                severity="critical",
                evidence_ids=f["evidence_ids"],
                explanation=f["message"],
            )
        )

    # 2. Temporal Paradox: Estimate predates incident
    if "estimate_predates_incident" in finding_codes:
        f = finding_codes["estimate_predates_incident"]
        score += 0.42
        details.append(
            FraudSignalDetail(
                code="estimate_predates_incident",
                label="Temporal paradox (estimate dated before incident)",
                weight=0.42,
                severity="critical",
                evidence_ids=f["evidence_ids"],
                explanation=f["message"],
            )
        )

    # 3. Material Amount Contradiction (Declared vs Estimate)
    if "amount_mismatch" in finding_codes:
        f = finding_codes["amount_mismatch"]
        ratio = float(f.get("ratio_diff", 0.5))
        w = 0.36 if ratio >= 1.5 else 0.24
        score += w
        details.append(
            FraudSignalDetail(
                code="amount_mismatch",
                label=f"Material amount discrepancy ({ratio:.0%})",
                weight=w,
                severity="high" if ratio >= 1.0 else "medium",
                evidence_ids=f["evidence_ids"],
                explanation=f["message"],
            )
        )

    # 4. Severity Overstatement (Declared "major" vs moderate/minor photo)
    if "severity_overstatement" in finding_codes:
        f = finding_codes["severity_overstatement"]
        score += 0.16
        details.append(
            FraudSignalDetail(
                code="severity_overstatement",
                label="Declared severity exceeds visual evidence",
                weight=0.16,
                severity="medium",
                evidence_ids=f["evidence_ids"],
                explanation=f["message"],
            )
        )

    # 5. Zone Mismatch (PDF vs Photo or Audio vs Form)
    for code, label, weight in [
        ("pdf_image_zone_mismatch", "Repair estimate zone contradicts visual damage zone", 0.28),
        ("audio_form_date_mismatch", "Verbal audio date contradicts written form", 0.30),
        ("audio_form_amount_mismatch", "Verbal audio amount contradicts written form", 0.26),
        ("audio_form_zone_mismatch", "Verbal audio zone contradicts written form", 0.22),
    ]:
        if code in finding_codes:
            f = finding_codes[code]
            score += weight
            details.append(
                FraudSignalDetail(
                    code=code,
                    label=label,
                    weight=weight,
                    severity="high" if weight >= 0.25 else "medium",
                    evidence_ids=f["evidence_ids"],
                    explanation=f["message"],
                )
            )

    # 6. Weak Contextual Signals (unwitnessed overnight + high claimed amount)
    if any(k in desc for k in ["overnight", "alleged", "no witness", "sans temoin", "nuit"]):
        w = 0.08
        score += w
        details.append(
            FraudSignalDetail(
                code="unwitnessed_overnight_claim",
                label="Unwitnessed / alleged overnight event wording",
                weight=w,
                severity="low",
                evidence_ids=[form_details.evidence_id] if form_details else [],
                explanation="Declaration evoquant un evenement nocturne non corrobore ('alleged/overnight').",
            )
        )

    if form_amt and float(form_amt.attributes.get("amount_eur", 0)) >= 7500:
        w = 0.07
        score += w
        details.append(
            FraudSignalDetail(
                code="high_claimed_amount",
                label="High claimed repair value (>= 7,500 EUR)",
                weight=w,
                severity="low",
                evidence_ids=[form_amt.evidence_id],
                explanation=f"Montant declare eleve ({float(form_amt.attributes['amount_eur']):.0f} EUR).",
            )
        )

    if policy_ev:
        days_since = int(policy_ev.attributes.get("days_since_inception", 999))
        if 0 <= days_since <= 30:
            w = 0.14
            score += w
            details.append(
                FraudSignalDetail(
                    code="early_policy_claim",
                    label="Claim shortly after policy inception (<= 30 days)",
                    weight=w,
                    severity="medium",
                    evidence_ids=[policy_ev.evidence_id],
                    explanation=f"Sinistre survenu seulement {days_since} jour(s) apres la prise d'effet de la police.",
                )
            )

    # 7. Optional LightGBM + SHAP Tabular ML Fusion
    ml_prob, shap_attrs = _score_tabular_ml(tabular_context)
    if ml_prob is not None:
        # Fuse calibrated cross-modal score (75%) with historical tabular ML risk (25%)
        score = 0.75 * min(1.0, score) + 0.25 * ml_prob
        if ml_prob >= 0.45:
            details.append(
                FraudSignalDetail(
                    code="tabular_lgbm_risk",
                    label=f"Tabular ML fraud propensity (LightGBM={ml_prob:.2f})",
                    weight=round(0.25 * ml_prob, 3),
                    severity="high" if ml_prob >= 0.7 else "medium",
                    evidence_ids=[policy_ev.evidence_id] if policy_ev else [],
                    explanation=(
                        f"Le modele LightGBM entraine sur historique FNOL estime une propension au risque "
                        f"de {ml_prob:.0%} (voir attributions SHAP)."
                    ),
                )
            )

    # Clause C-03 ethical check: Missing evidence alone MUST NOT inflate fraud score!
    only_missing_doc = (
        "missing_repair_estimate" in finding_codes
        and len(details) == 0
    )
    if only_missing_doc:
        final_score = 0.15
        risk_level = "unknown"
        signal_strings = [
            "Piece justificative manquante (devis) : risque de fraude non evaluable (Clause C-03 — une piece manquante ne prouve pas la fraude)."
        ]
    else:
        final_score = round(float(np.clip(score, 0.05, 0.98)), 2)
        if final_score >= settings.fraud_review_threshold:
            risk_level = "high"
        elif final_score >= 0.30:
            risk_level = "medium"
        else:
            risk_level = "low"
        signal_strings = (
            [f"[{d.severity.upper()}] {d.label}: {d.explanation}" for d in details]
            if details
            else ["Aucune incoherence materielle detectee entre les modalites disponibles."]
        )

    return FraudEngineOutput(
        assessment=FraudAssessment(score=final_score, signals=signal_strings),
        fraud_risk_level=risk_level,
        signal_details=details,
        shap_attributions=shap_attrs,
        ml_probability=ml_prob,
    )
