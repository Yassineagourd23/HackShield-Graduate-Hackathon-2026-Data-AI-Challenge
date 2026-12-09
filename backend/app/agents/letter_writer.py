"""Settlement & Notification Letter Generator — strictly compliant with AXA ethical guidelines."""

from __future__ import annotations

from datetime import date

from app.schemas import ClaimDecision, EvidenceStore, PolicyTerms


def generate_settlement_letter(
    decision: ClaimDecision,
    evidence_store: EvidenceStore,
    policy_terms: PolicyTerms,
) -> str:
    """Draft a clear, compliant French client communication grounded in verified citations."""
    today = date.today().isoformat()
    ev_map = evidence_store.evidence_map()
    inc_date = (
        ev_map["ev-form-incident-date"].attributes.get("incident_date", "N/A")
        if "ev-form-incident-date" in ev_map else "N/A"
    )
    citations_str = ", ".join(decision.citations)

    if decision.decision == "covered" and decision.route == "automatic":
        return (
            f"VeriClaim Mutual — Service Indemnisation Automobile\n"
            f"Date : {today} | Dossier : {decision.claim_id} | Police : {policy_terms.policy_id}\n\n"
            f"Objet : Accord d'indemnisation suite a votre sinistre du {inc_date}\n\n"
            f"Madame, Monsieur,\n\n"
            f"Nous avons le plaisir de vous informer que l'analyse de votre dossier {decision.claim_id} "
            f"est terminee. Conformement a votre contrat ({policy_terms.product}, clauses C-01 et C-05), "
            f"votre sinistre est pris en charge.\n\n"
            f"Detail du reglement :\n"
            f"- Montant du devis valide : {decision.estimated_repair_eur or 0:.2f} EUR TTC\n"
            f"- Franchise contractuelle deduite : {policy_terms.deductible_eur or 0:.2f} EUR\n"
            f"- Montant net d'indemnisation : {decision.eligible_amount_eur or 0:.2f} EUR\n\n"
            f"References de tracabilite verifiees : [{citations_str}]\n\n"
            f"Cordialement,\n"
            f"L'equipe Gestion Sinistres — VeriClaim Mutual (Prototype Hackathon)"
        )

    if decision.decision == "not_covered":
        return (
            f"VeriClaim Mutual — Service Indemnisation Automobile\n"
            f"Date : {today} | Dossier : {decision.claim_id} | Police : {policy_terms.policy_id}\n\n"
            f"Objet : Notification de non-prise en charge — Dossier {decision.claim_id}\n\n"
            f"Madame, Monsieur,\n\n"
            f"Apres examen approfondi de votre declaration du {inc_date} et des garanties de votre contrat "
            f"{policy_terms.policy_id} ({policy_terms.product}), nous ne sommes malheureusement pas en mesure "
            f"d'accorder une prise en charge pour ce sinistre.\n\n"
            f"Motif contractuel : {decision.explanation}\n\n"
            f"Si vous disposez d'elements complementaires ou souhaitez contester cette decision, "
            f"vous pouvez demander un reexamen par un gestionnaire dedie.\n"
            f"References de tracabilite verifiees : [{citations_str}]\n\n"
            f"Cordialement,\n"
            f"L'equipe Gestion Sinistres — VeriClaim Mutual (Prototype Hackathon)"
        )

    if decision.route == "fraud_review":
        # ETHICAL GUARDRAIL: Never accuse the customer of fraud in external correspondence!
        return (
            f"VeriClaim Mutual — Service Verification Sinistres\n"
            f"Date : {today} | Dossier : {decision.claim_id} | Police : {policy_terms.policy_id}\n\n"
            f"Objet : Verification complementaire en cours — Dossier {decision.claim_id}\n\n"
            f"Madame, Monsieur,\n\n"
            f"Nous accusons reception de votre dossier de sinistre {decision.claim_id} relatif a l'evenement "
            f"du {inc_date}. Certains elements de votre dossier necessitent une verification approfondie "
            f"par un gestionnaire specialise avant qu'une decision ne puisse etre arretee.\n\n"
            f"Un conseiller vous contactera prochainement afin de clarifier les pieces transmises. "
            f"Aucune decision definitive n'a ete prise a ce stade.\n"
            f"References internes de dossier : [{citations_str}]\n\n"
            f"Cordialement,\n"
            f"L'equipe Gestion Sinistres — VeriClaim Mutual (Prototype Hackathon)"
        )

    # Human review (missing evidence / low quality / ambiguity)
    return (
        f"VeriClaim Mutual — Service Indemnisation Automobile\n"
        f"Date : {today} | Dossier : {decision.claim_id} | Police : {policy_terms.policy_id}\n\n"
        f"Objet : Demande de pieces complementaires — Dossier {decision.claim_id}\n\n"
        f"Madame, Monsieur,\n\n"
        f"Suite a votre declaration de sinistre du {inc_date} (dossier {decision.claim_id}), "
        f"notre examen initial indique que des elements justificatifs complementaires sont necessaires "
        f"pour finaliser l'instruction de votre demande (clause C-03).\n\n"
        f"Elements requis / points a verifier :\n"
        + "\n".join(f"- {issue}" for issue in (decision.consistency_issues or ["Devis detaille et photos nettes des dommages."]))
        + f"\n\nVotre dossier a ete confie a un gestionnaire humain qui assurera le suivi.\n"
        f"References de tracabilite verifiees : [{citations_str}]\n\n"
        f"Cordialement,\n"
        f"L'equipe Gestion Sinistres — VeriClaim Mutual (Prototype Hackathon)"
    )
