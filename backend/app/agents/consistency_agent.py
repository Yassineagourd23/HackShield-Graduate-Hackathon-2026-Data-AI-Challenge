"""Cross-Modal Consistency Auditor — operates exclusively on EvidenceStore."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from app.config import settings
from app.schemas import ConsistencyReport, EvidenceStore


@dataclass
class ConsistencyAuditResult:
    report: ConsistencyReport
    findings: list[dict] = field(default_factory=list)


def run_consistency_auditor(evidence_store: EvidenceStore) -> ConsistencyAuditResult:
    """Cross-check form, images, repair estimate PDFs, audio, and policy strictly via EvidenceStore."""
    ev_map = evidence_store.evidence_map()
    issues: list[str] = []
    findings: list[dict] = []
    inconsistent_flag = False
    ambiguous_flag = False

    form_date_ev = ev_map.get("ev-form-incident-date")
    form_details_ev = ev_map.get("ev-form-incident-details")
    form_amt_ev = ev_map.get("ev-form-declared-amount")
    policy_ev = ev_map.get("ev-policy-coverage-status")

    pdf_amount_evs = [
        e for e in evidence_store.evidences
        if e.source_type == "pdf" and e.attributes.get("amount_eur") is not None
    ]
    pdf_date_evs = [
        e for e in evidence_store.evidences
        if e.source_type == "pdf" and e.attributes.get("estimate_date") is not None
    ]
    pdf_zone_evs = [
        e for e in evidence_store.evidences
        if e.source_type == "pdf" and e.attributes.get("normalized_zones")
    ]
    image_evs = [e for e in evidence_store.evidences if e.source_type == "image"]
    audio_evs = [
        e for e in evidence_store.evidences
        if e.source_type == "audio" and not e.attributes.get("low_quality") and not e.attributes.get("extraction_failed")
    ]

    incident_type = (
        str(form_details_ev.attributes.get("incident_type", "collision")).lower()
        if form_details_ev else "collision"
    )
    declared_zones = (
        list(form_details_ev.attributes.get("declared_zones", []))
        if form_details_ev else []
    )
    declared_severity = (
        str(form_details_ev.attributes.get("declared_severity", "moderate")).lower()
        if form_details_ev else "moderate"
    )

    # 1. Prompt-Injection Security Breach Check
    inj_evs = [e for e in evidence_store.evidences if e.attributes.get("prompt_injection")]
    if inj_evs:
        inconsistent_flag = True
        msg = "Tentative d'injection de prompt detectee dans une piece justificative (Document Firewall)."
        issues.append(msg)
        findings.append({
            "code": "prompt_injection_attack",
            "severity": "critical",
            "evidence_ids": [e.evidence_id for e in inj_evs],
            "message": msg,
        })

    # 2. Policy effective date window check
    if policy_ev and not policy_ev.attributes.get("incident_within_policy_dates", True):
        inconsistent_flag = True
        msg = (
            f"Date du sinistre hors periode de validite de la police "
            f"({policy_ev.attributes.get('effective_from')} -> {policy_ev.attributes.get('effective_to')})."
        )
        issues.append(msg)
        findings.append({
            "code": "outside_policy_dates",
            "severity": "high",
            "evidence_ids": [e.evidence_id for e in (form_date_ev, policy_ev) if e],
            "message": msg,
        })

    # 3. Missing repair estimate on a collision claim (Clause C-03 -> human review, NOT fraud!)
    if incident_type == "collision" and not pdf_amount_evs:
        ambiguous_flag = True
        msg = "Devis de reparation manquant pour une declaration de collision (piece requise par C-03)."
        issues.append(msg)
        findings.append({
            "code": "missing_repair_estimate",
            "severity": "medium",
            "evidence_ids": [form_details_ev.evidence_id] if form_details_ev else [],
            "message": msg,
        })

    # 4. Low quality or missing files
    bad_quality_evs = [
        e for e in evidence_store.evidences
        if e.attributes.get("low_quality") or e.attributes.get("missing") or e.attributes.get("extraction_failed")
    ]
    if bad_quality_evs:
        ambiguous_flag = True
        msg = (
            f"{len(bad_quality_evs)} piece(s) manquante(s), corrompue(s) ou de qualite insuffisante "
            f"({', '.join(e.evidence_id for e in bad_quality_evs)})."
        )
        issues.append(msg)
        findings.append({
            "code": "low_quality_or_missing_attachment",
            "severity": "medium",
            "evidence_ids": [e.evidence_id for e in bad_quality_evs],
            "message": msg,
        })

    # 5. Temporal Paradox: Estimate dated BEFORE incident date! (Applies to covered-type collision claims)
    if form_date_ev and pdf_date_evs and "mechanical" not in incident_type:
        try:
            inc_date = date.fromisoformat(str(form_date_ev.attributes["incident_date"]))
            for pd_ev in pdf_date_evs:
                est_date = date.fromisoformat(str(pd_ev.attributes["estimate_date"]))
                delta_days = (est_date - inc_date).days
                if delta_days < 0:
                    inconsistent_flag = True
                    msg = (
                        f"Incoherence temporelle majeure: le devis est date du {est_date.isoformat()}, "
                        f"soit {abs(delta_days)} jour(s) AVANT le sinistre declare ({inc_date.isoformat()})."
                    )
                    issues.append(msg)
                    findings.append({
                        "code": "estimate_predates_incident",
                        "severity": "critical",
                        "evidence_ids": [form_date_ev.evidence_id, pd_ev.evidence_id],
                        "delta_days": delta_days,
                        "message": msg,
                    })
                elif delta_days > 60:
                    ambiguous_flag = True
                    msg = f"Delai inhabituel de {delta_days} jours entre le sinistre et le devis."
                    issues.append(msg)
                    findings.append({
                        "code": "delayed_estimate",
                        "severity": "low",
                        "evidence_ids": [form_date_ev.evidence_id, pd_ev.evidence_id],
                        "delta_days": delta_days,
                        "message": msg,
                    })
        except ValueError:
            pass

    # 6. Amount Contradiction: Declared amount vs Repair Estimate TTC (Collision payout claims)
    if form_amt_ev and pdf_amount_evs and "mechanical" not in incident_type:
        declared_amt = float(form_amt_ev.attributes["amount_eur"])
        pdf_ev = pdf_amount_evs[0]
        pdf_amt = float(pdf_ev.attributes["amount_eur"])
        if pdf_amt > 0:
            ratio_diff = abs(declared_amt - pdf_amt) / pdf_amt
            if ratio_diff > settings.amount_mismatch_ratio_threshold:
                inconsistent_flag = True
                msg = (
                    f"Ecart materiel de montant: {declared_amt:.0f} EUR declares dans le formulaire "
                    f"contre {pdf_amt:.0f} EUR TTC sur le devis ({ratio_diff:.0%} d'ecart)."
                )
                issues.append(msg)
                findings.append({
                    "code": "amount_mismatch",
                    "severity": "high" if ratio_diff > 1.0 else "medium",
                    "ratio_diff": round(ratio_diff, 3),
                    "evidence_ids": [form_amt_ev.evidence_id, pdf_ev.evidence_id],
                    "message": msg,
                })

    # 7. Cross-Modal Zone & Severity Check (Form vs Image vs PDF)
    usable_images = [
        e for e in image_evs
        if not e.attributes.get("low_quality") and not e.attributes.get("missing")
    ]
    damaged_images = [e for e in usable_images if e.attributes.get("damage_detected")]
    clear_images = [e for e in usable_images if e.attributes.get("severity") == "none"]

    if incident_type == "collision" and usable_images:
        # Declared zone vs intact image of that exact zone
        for dz in declared_zones:
            if dz == "unspecified":
                continue
            matching_clear = [e for e in clear_images if e.attributes.get("normalized_zone") == dz]
            matching_damaged = [e for e in damaged_images if e.attributes.get("normalized_zone") == dz]
            if matching_clear and not matching_damaged:
                ambiguous_flag = True
                msg = (
                    f"La zone declaree ('{dz}') ne presente aucun dommage visible sur "
                    f"la photo correspondante ({matching_clear[0].evidence_id})."
                )
                issues.append(msg)
                findings.append({
                    "code": "declared_zone_undamaged_in_photo",
                    "severity": "medium",
                    "evidence_ids": [e.evidence_id for e in (form_details_ev, matching_clear[0]) if e],
                    "message": msg,
                })

        # Declared severe/major damage vs moderate/minor photo
        if declared_severity == "severe" and damaged_images:
            max_img_sev = (
                "severe" if any(e.attributes.get("severity") == "severe" for e in damaged_images)
                else "moderate" if any(e.attributes.get("severity") == "moderate" for e in damaged_images)
                else "minor"
            )
            if max_img_sev != "severe":
                inconsistent_flag = True
                msg = (
                    f"Gravite declaree 'majeure/severe' mais les photos montrent uniquement "
                    f"des dommages de gravite '{max_img_sev}'."
                )
                issues.append(msg)
                findings.append({
                    "code": "severity_overstatement",
                    "severity": "medium",
                    "evidence_ids": [e.evidence_id for e in (form_details_ev, damaged_images[0]) if e],
                    "message": msg,
                })

    # PDF zone vs Image damaged zone mismatch
    if pdf_zone_evs and damaged_images:
        pdf_zones = set(pdf_zone_evs[0].attributes.get("normalized_zones", []))
        img_zones = {e.attributes.get("normalized_zone") for e in damaged_images} - {"unspecified", None}
        if pdf_zones and img_zones and pdf_zones.isdisjoint(img_zones):
            inconsistent_flag = True
            msg = (
                f"Contradiction de zone entre le devis ({', '.join(sorted(pdf_zones))}) "
                f"et les dommages visibles sur photo ({', '.join(sorted(img_zones))})."
            )
            issues.append(msg)
            findings.append({
                "code": "pdf_image_zone_mismatch",
                "severity": "high",
                "evidence_ids": [pdf_zone_evs[0].evidence_id, damaged_images[0].evidence_id],
                "message": msg,
            })

    # 8. Audio vs Form Cross-Check (4th Modality!)
    for a_ev in audio_evs:
        a_date = a_ev.attributes.get("mentioned_date")
        if a_date and form_date_ev and a_date != form_date_ev.attributes.get("incident_date"):
            inconsistent_flag = True
            msg = (
                f"Contradiction audio/formulaire sur la date: '{a_date}' mentionne a l'oral "
                f"contre '{form_date_ev.attributes.get('incident_date')}' dans le formulaire."
            )
            issues.append(msg)
            findings.append({
                "code": "audio_form_date_mismatch",
                "severity": "high",
                "evidence_ids": [a_ev.evidence_id, form_date_ev.evidence_id],
                "message": msg,
            })

        a_amt = a_ev.attributes.get("mentioned_amount_eur")
        if a_amt and form_amt_ev:
            f_amt = float(form_amt_ev.attributes["amount_eur"])
            if f_amt > 0 and abs(float(a_amt) - f_amt) / f_amt > 0.35:
                inconsistent_flag = True
                msg = (
                    f"Contradiction audio/formulaire sur le montant: {float(a_amt):.0f} EUR a l'oral "
                    f"contre {f_amt:.0f} EUR declares."
                )
                issues.append(msg)
                findings.append({
                    "code": "audio_form_amount_mismatch",
                    "severity": "high",
                    "evidence_ids": [a_ev.evidence_id, form_amt_ev.evidence_id],
                    "message": msg,
                })

        a_zones = set(a_ev.attributes.get("mentioned_zones", [])) - {"unspecified"}
        f_zones = set(declared_zones) - {"unspecified"}
        if a_zones and f_zones and a_zones.isdisjoint(f_zones):
            inconsistent_flag = True
            msg = (
                f"Contradiction audio/formulaire sur la zone impactee: audio={sorted(a_zones)} "
                f"vs formulaire={sorted(f_zones)}."
            )
            issues.append(msg)
            findings.append({
                "code": "audio_form_zone_mismatch",
                "severity": "medium",
                "evidence_ids": [a_ev.evidence_id, form_details_ev.evidence_id] if form_details_ev else [a_ev.evidence_id],
                "message": msg,
            })

    if inconsistent_flag:
        status = "inconsistent"
    elif ambiguous_flag:
        status = "ambiguous"
    else:
        status = "consistent"

    return ConsistencyAuditResult(
        report=ConsistencyReport(status=status, issues=issues),
        findings=findings,
    )
