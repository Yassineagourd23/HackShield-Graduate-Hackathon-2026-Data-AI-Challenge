"""Case Copilot Q&A Agent — intelligent, grounded Q&A strictly over EvidenceStore with verified citations."""

from __future__ import annotations

import json
import re

from app.config import settings
from app.schemas import CopilotAnswer, FullPipelineResult
from app.validators import validate_citations


CLAUSE_RE = re.compile(r"\bc[-\s]?0?([1-5])\b", re.I)
EVIDENCE_RE = re.compile(r"\b(ev-[a-z0-9-]+)\b", re.I)

CLAUSE_FALLBACK_DESC = {
    "C-01": ("Collision damage", "Couvre les dommages collision lorsque l'accident survient pendant la validité de la police et que les dégâts sont cohérents."),
    "C-02": ("Mechanical failure", "Exclut les pannes mécaniques sans collision assurée de la garantie dommages collision."),
    "C-03": ("Evidence requirement", "Exige des preuves raisonnables des dommages ; une pièce manquante ne prouve pas la fraude mais requiert une revue humaine."),
    "C-04": ("Fraud review", "Impose une revue fraude en cas de contradictions matérielles (dates, montants, récit) ; un signal ne constitue pas une preuve de fraude."),
    "C-05": ("Deductible", "Soustrait la franchise contractuelle du montant de réparation éligible lorsqu'un sinistre est accepté."),
}


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zA-Z0-9éèêàçîôûù_-]{3,}", text.lower())}


def answer_case_question(result: FullPipelineResult, question: str) -> CopilotAnswer:
    """Answer adjuster questions strictly grounded in EvidenceStore + contract clauses."""
    q_raw = question.strip()
    q = q_raw.lower()
    store = result.evidence_store
    dec = result.decision
    ev_map = store.evidence_map()
    ev_ids = list(ev_map.keys())
    clause_map = {c.clause_id: c for c in result.retrieved_clauses}
    valid_clauses = set(clause_map.keys()) | set(CLAUSE_FALLBACK_DESC.keys())

    # Optional LiteLLM mode if API key is configured in .env
    if settings.llm_enabled:
        try:
            import litellm

            prompt = (
                "You are VeriClaim Case Copilot for an AXA insurance adjuster. "
                "Answer naturally and concisely in the user's language (French or English) "
                "using ONLY the structured EvidenceStore and Decision below. Never invent facts.\n"
                f"Return JSON with keys: answer (string), citations (list of IDs strictly from {ev_ids + sorted(valid_clauses)}).\n"
                f"Question: {q_raw}\n"
                f"EvidenceStore: {json.dumps(store.model_dump(mode='json'), ensure_ascii=False)}\n"
                f"Decision: {json.dumps(dec.model_dump(mode='json'), ensure_ascii=False)}"
            )
            resp = litellm.completion(
                model=settings.llm_model,
                api_key=settings.llm_api_key,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                timeout=settings.llm_timeout_seconds,
                response_format={"type": "json_object"},
            )
            parsed = json.loads(resp.choices[0].message.content)
            cites = [c for c in parsed.get("citations", []) if c in ev_map or c in valid_clauses]
            if cites or parsed.get("answer"):
                return CopilotAnswer(
                    claim_id=result.claim_id,
                    question=q_raw,
                    answer=str(parsed.get("answer", "")),
                    citations=cites,
                    citation_valid=True,
                    mode="hybrid_litellm",
                )
        except Exception:
            pass

    cites: list[str] = []

    # 1. Greetings / Help
    if re.fullmatch(r"(bonjour|bonsoir|salut|salam|slm|hello|hi|hey|coucou|aide|help)[!?. ]*", q):
        cites = dec.citations[:3]
        ans = (
            f"Bonjour ! Je suis le Copilot ancré sur l'EvidenceStore du dossier {result.claim_id} "
            f"(statut actuel : {dec.decision} · routage {dec.route}). "
            f"Vous pouvez m'interroger sur : une clause précise (ex: C-01 à C-05), une preuve (ev-*), "
            f"le calcul de la franchise, les dates, les photos/devis manquants, le risque de fraude, "
            f"ou la preuve d'isolation de l'Arbitre Aveugle."
        )
        return CopilotAnswer(
            claim_id=result.claim_id, question=q_raw, answer=ans, citations=cites, citation_valid=True, mode="deterministic_grounded"
        )

    # 2. Specific Clause Query (e.g., "C04", "C-04", "clause C3", "C-05")
    cm = CLAUSE_RE.search(q_raw)
    if cm:
        cid = f"C-0{cm.group(1)}"
        cl_obj = clause_map.get(cid)
        title = cl_obj.title if cl_obj else CLAUSE_FALLBACK_DESC[cid][0]
        text = cl_obj.text if cl_obj else CLAUSE_FALLBACK_DESC[cid][1]
        is_cited = cid in dec.citations
        cites = [cid]

        if is_cited:
            status_msg = (
                f"OUI, la clause {cid} ({title}) EST activée et citée dans la décision de ce dossier "
                f"({dec.decision} / {dec.route})."
            )
            if cid == "C-03":
                status_msg += f" Motifs relevés : {'; '.join(dec.consistency_issues) or 'pièce justificative incomplète'}."
            elif cid == "C-04":
                status_msg += f" Score de fraude : {dec.fraud_score:.0%} ({len(dec.fraud_signal_details)} signal/signaux)."
            elif cid == "C-05":
                status_msg += f" Franchise déduite : {dec.deductible_eur or 0:.0f} EUR -> indemnité nette : {dec.eligible_amount_eur or 0:.0f} EUR."
        else:
            status_msg = (
                f"NON, la clause {cid} ({title}) n'est PAS déclenchée sur le dossier {result.claim_id}. "
                f"Les clauses actuellement appliquées sont : {', '.join(c for c in dec.citations if c.startswith('C-')) or 'aucune'} "
                f"(décision '{dec.decision}', routage '{dec.route}')."
            )
            if cid == "C-04" and dec.route == "human_review":
                status_msg += " Note éthique : l'absence de pièce ou une ambiguïté relève de C-03 (revue humaine) et non de C-04 (fraude)."
            for c_act in dec.citations:
                if c_act.startswith("C-") and c_act not in cites:
                    cites.append(c_act)

        ans = f"{status_msg} Texte de {cid} : « {text} »"
        return CopilotAnswer(
            claim_id=result.claim_id, question=q_raw, answer=ans, citations=cites, citation_valid=True, mode="deterministic_grounded"
        )

    # 3. Specific Evidence ID lookup (e.g., "ev-form-incident-date")
    em = EVIDENCE_RE.search(q_raw)
    if em and em.group(1).lower() in ev_map:
        eid = em.group(1).lower()
        ev = ev_map[eid]
        ans = (
            f"Preuve [{ev.evidence_id}] (source={ev.source_type}, confiance={ev.confidence:.0%}, "
            f"réf={ev.source_ref}) : {ev.claim} "
            f"Citée dans la décision : {'oui' if eid in dec.citations else 'non'}."
        )
        return CopilotAnswer(
            claim_id=result.claim_id, question=q_raw, answer=ans, citations=[eid], citation_valid=True, mode="deterministic_grounded"
        )

    # 4. Dates / Policy Window / Timeline
    if any(k in q for k in ["date", "quand", "when", "delai", "délai", "expire", "validit", "periode", "période", "temporel"]):
        inc_ev = ev_map.get("ev-form-incident-date")
        pol_ev = ev_map.get("ev-policy-coverage-status")
        pdf_dates = [e for e in store.evidences if e.source_type == "pdf" and e.attributes.get("estimate_date")]
        parts = []
        if inc_ev:
            cites.append(inc_ev.evidence_id)
            parts.append(f"Date du sinistre déclarée : {inc_ev.attributes.get('incident_date')}")
        if pol_ev:
            cites.append(pol_ev.evidence_id)
            in_win = "valide" if pol_ev.attributes.get("incident_within_policy_dates") else "HORS VALIDITÉ"
            parts.append(
                f"Validité police {pol_ev.attributes.get('policy_id')} : "
                f"{pol_ev.attributes.get('effective_from')} -> {pol_ev.attributes.get('effective_to')} ({in_win})"
            )
        if pdf_dates:
            cites.append(pdf_dates[0].evidence_id)
            parts.append(f"Date du devis PDF : {pdf_dates[0].attributes.get('estimate_date')}")
        else:
            parts.append("Date de devis : aucun devis joint")
        ans = " · ".join(parts) + "."

    # 5. Missing Documents / PDF / Prompt Injection Firewall
    elif any(k in q for k in ["devis", "pdf", "manqu", "missing", "document", "piece", "pièce", "firewall", "injection"]):
        pdf_evs = [e for e in store.evidences if e.source_type == "pdf"]
        if dec.prompt_injection_detected:
            inj = [e.evidence_id for e in pdf_evs if e.attributes.get("prompt_injection")]
            cites = inj + ["C-04"]
            ans = (
                "ALERTE DOCUMENT FIREWALL : une tentative d'injection de prompt a été détectée et mise en quarantaine "
                "dans une pièce justificative. Le dossier a été escaladé en revue fraude (Clause C-04)."
            )
        elif pdf_evs:
            cites = [e.evidence_id for e in pdf_evs]
            ans = f"{len(pdf_evs)} preuve(s) documentaire(s) extraite(s) : " + " | ".join(f"[{e.evidence_id}] {e.claim}" for e in pdf_evs)
        else:
            cites = [e for e in ("ev-form-incident-details", "C-03") if e in ev_map or e in valid_clauses]
            ans = (
                f"Aucun devis de réparation (PDF/TXT) n'a été joint au dossier {result.claim_id}. "
                "Conformément à la Clause C-03, l'absence de justificatif n'est pas considérée comme une fraude "
                "mais déclenche une revue humaine pour demande de pièce complémentaire."
            )

    # 6. Fraud / Contradictions / SHAP
    elif any(k in q for k in ["fraud", "fraude", "risk", "risque", "suspect", "contradiction", "incoh", "shap", "siu"]):
        if dec.fraud_signal_details:
            bullets = "; ".join(f"{s.label} (+{s.weight*100:.0f}%)" for s in dec.fraud_signal_details)
            for s in dec.fraud_signal_details:
                for eid in s.evidence_ids:
                    if eid not in cites and eid in ev_map:
                        cites.append(eid)
            cites.append("C-04")
            ans = (
                f"Score de risque de fraude : {dec.fraud_score:.0%} (niveau {dec.fraud_risk}). "
                f"Signaux détectés : {bullets}. "
                f"Garde-fou éthique (C-04) : ces signaux motivent une vérification SIU humaine sans accusation automatique."
            )
        else:
            cites = dec.citations[:4]
            ans = (
                f"Aucun signal matériel de fraude détecté sur {result.claim_id} "
                f"(score={dec.fraud_score:.0%}, niveau={dec.fraud_risk}, cohérence='{dec.consistency_status}'). "
                f"{dec.fraud_signals[0] if dec.fraud_signals else ''}"
            )

    # 7. Amount / Deductible / Payout Math
    elif any(k in q for k in ["amount", "montant", "deductible", "franchise", "eur", "euro", "cout", "coût", "cost", "pay", "indemni", "calcul", "rembours"]):
        for eid in ("ev-form-declared-amount", "ev-pdf-estimate-amount", "ev-policy-coverage-status"):
            if eid in ev_map:
                cites.append(eid)
        cites.append("C-05")
        declared = ev_map["ev-form-declared-amount"].attributes.get("amount_eur") if "ev-form-declared-amount" in ev_map else None
        if dec.eligible_amount_eur is not None:
            ans = (
                f"Calcul d'indemnisation (Clause C-05) : montant devis validé = {dec.estimated_repair_eur or 0:.0f} EUR TTC, "
                f"franchise contractuelle = {dec.deductible_eur or 0:.0f} EUR -> "
                f"montant net éligible = {dec.eligible_amount_eur:.0f} EUR."
            )
        else:
            ans = (
                f"Aucun paiement n'est arrêté car la décision est '{dec.decision}' (routage '{dec.route}'). "
                f"Montant déclaré : {declared or 'N/A'} EUR · Devis vérifié : {dec.estimated_repair_eur or 'manquant'} EUR · "
                f"Franchise police : {dec.deductible_eur or 0:.0f} EUR."
            )

    # 8. Vision / Photos / VehiDE / Damage
    elif any(k in q for k in ["image", "photo", "damage", "dommage", "degat", "dégât", "vision", "yolo", "vehide", "flou", "blur", "zone"]):
        img_evs = [e for e in store.evidences if e.source_type == "image"]
        cites = [e.evidence_id for e in img_evs]
        if img_evs:
            ans = f"{len(img_evs)} preuve(s) visuelle(s) : " + " | ".join(f"[{e.evidence_id}] {e.claim}" for e in img_evs)
        else:
            cites = [e for e in ("ev-form-incident-details", "C-03") if e in ev_map or e in valid_clauses]
            ans = f"Aucune photo de dommage n'a été transmise pour le dossier {result.claim_id}."

    # 9. Audio / Voice Modality
    elif any(k in q for k in ["audio", "vocal", "voix", "whisper", "transcript", "oral"]):
        aud_evs = [e for e in store.evidences if e.source_type == "audio"]
        if aud_evs:
            cites = [e.evidence_id for e in aud_evs]
            ans = " | ".join(f"[{e.evidence_id}] {e.claim}" for e in aud_evs)
        else:
            cites = dec.citations[:2]
            ans = f"Aucune déclaration vocale (audio) n'est jointe au dossier {result.claim_id}."

    # 10. Blind Arbiter / Traceability / Proof
    elif any(k in q for k in ["blind", "aveugle", "arbiter", "arbitre", "trace", "audit", "hash", "schema", "preuve", "isolation"]):
        cites = dec.citations
        ans = (
            f"Preuve d'Arbitre Aveugle : module arbiter.py sans aucun import fichier "
            f"(blind_arbiter_verified={dec.blind_arbiter_verified}, SHA-256={dec.blind_arbiter_payload_hash}). "
            f"Entrée reçue : uniquement les {len(store.evidences)} preuves typées de l'EvidenceStore "
            f"(JSON Schema 2020-12 valide={result.schema_valid}). "
            f"Validateur 3 niveaux : valid={dec.citation_validation.valid}."
        )

    # 11. Clauses general / Contract / Policy
    elif any(k in q for k in ["clause", "contrat", "contract", "policy", "police", "garantie", "exclusion"]):
        top_clauses = result.retrieved_clauses[:3]
        cites = [c.clause_id for c in top_clauses]
        if "ev-policy-coverage-status" in ev_map:
            cites.append("ev-policy-coverage-status")
        summary = " | ".join(f"{c.clause_id} ({c.title}, score {c.score:.0%})" for c in top_clauses)
        pol_claim = ev_map["ev-policy-coverage-status"].claim if "ev-policy-coverage-status" in ev_map else ""
        ans = f"{pol_claim} Clauses principales récupérées par le RAG hybride : {summary}."

    # 12. Why / Decision / Next Action
    elif any(k in q for k in ["pourquoi", "why", "decision", "décision", "route", "statut", "que faire", "action", "etape", "étape", "humain"]):
        cites = dec.citations
        next_step = (
            "Demander les pièces manquantes au client (devis / photos nettes) avant ré-instruction."
            if dec.route == "human_review"
            else "Transmettre à l'équipe enquête SIU pour vérification contradictoire (sans accusation automatique)."
            if dec.route == "fraud_review"
            else "Dossier clôturable automatiquement et lettre prête à l'envoi."
        )
        ans = (
            f"Décision : {dec.decision.upper()} · Routage : {dec.route} (confiance {dec.confidence:.0%}). "
            f"Explication : {dec.explanation} Action recommandée : {next_step}"
        )

    # 13. Smart token-overlap retrieval over EvidenceStore & Clauses (for any other question!)
    else:
        q_toks = _tokens(q_raw)
        scored_evs = sorted(
            [(len(q_toks & _tokens(f"{e.evidence_id} {e.claim} {e.source_type}")), e) for e in store.evidences],
            key=lambda x: x[0],
            reverse=True,
        )
        scored_cls = sorted(
            [(len(q_toks & _tokens(f"{c.clause_id} {c.title} {c.text}")), c) for c in result.retrieved_clauses],
            key=lambda x: x[0],
            reverse=True,
        )
        best_ev_score, best_ev = scored_evs[0] if scored_evs else (0, None)
        best_cl_score, best_cl = scored_cls[0] if scored_cls else (0, None)

        if best_ev and best_ev_score > 0:
            cites.append(best_ev.evidence_id)
            extra = f" Clause associée : {best_cl.clause_id} ({best_cl.title})." if best_cl and best_cl_score > 0 else ""
            if best_cl and best_cl_score > 0:
                cites.append(best_cl.clause_id)
            ans = f"Élément le plus pertinent trouvé dans l'EvidenceStore [{best_ev.evidence_id}] : {best_ev.claim}{extra}"
        elif best_cl and best_cl_score > 0:
            cites.append(best_cl.clause_id)
            ans = f"Clause contractuelle la plus pertinente [{best_cl.clause_id} · {best_cl.title}] : {best_cl.text}"
        else:
            cites = dec.citations[:3]
            ans = (
                f"Je n'ai pas trouvé d'élément spécifique pour « {q_raw} » dans l'EvidenceStore de {result.claim_id}. "
                f"Essayez de demander des détails sur : une clause (C-01 à C-05), la franchise, les dates, "
                f"les photos, le devis manquant, les signaux de fraude ou l'Arbitre Aveugle."
            )

    if not cites:
        cites = dec.citations[:3]

    check = validate_citations(
        citations=cites,
        decision=dec.decision,
        route=dec.route,
        evidence_store=store,
        valid_clause_ids=valid_clauses,
        eligible_amount_eur=dec.eligible_amount_eur,
    )
    return CopilotAnswer(
        claim_id=result.claim_id,
        question=q_raw,
        answer=ans,
        citations=cites,
        citation_valid=check.level1_existence_ok,
        mode="deterministic_grounded",
    )
