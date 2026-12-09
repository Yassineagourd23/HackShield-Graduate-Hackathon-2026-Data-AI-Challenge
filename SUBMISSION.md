# Checklist de rendu — VeriClaim Shield | Squad IGOV (Yassine Agourd & Omar Chekroun)

## A remettre

- [x] depot lisible avec instructions d'installation (`README.md`, `start_vericlaim.ps1`) ;
- [x] prototype executable sur les 4 cas officiels + `data/sample-claim` + vrais cas VehiDE ;
- [x] schema et contrat strict de l'`EvidenceStore` (`backend/app/schemas/models.py` valide contre `contracts/evidence-store.schema.json` Draft 2020-12) ;
- [x] decisions avec citations verifiables a 3 niveaux (`backend/app/validators/citations.py`, 0% citations inventees) ;
- [x] score de fraude hybride (signaux cross-modaux + LightGBM/TreeSHAP sur Kaggle CC0) et explication des signaux ;
- [x] gestion complete des 5 etats d'erreur (`invalid_input`, `low_quality`, `extraction_failed`, `citation_invalid`, `needs_human_review`) + Document Prompt-Injection Firewall ;
- [x] evaluation rigoureuse avec protocole et chiffres (`backend/eval/run_benchmark.py`, 80 cas holdout separes, 8 perturbations, 500 photos VehiDE test, 2 313 sinistres fraude test) ;
- [x] limites, cout, latence (moyenne & p95) et risques documentes (`README.md` + rapport PDF) ;
- [x] demonstration interactive (Next.js Client Intake + Adjuster Workbench + Click-to-Trace + 1-Click Chaos Simulator + Copilot + Eval/LLMOps Dashboard) ;
- [x] aucune donnee personnelle ni secret dans le depot (`.env` et datasets bruts dans `.gitignore`).

## Format de demonstration (5 a 8 minutes)

1. **Dossier normal (`CLM-SYN-001` & `CLM-VEHIDE-REAL-001`)** : montrer l'execution du graphe multi-agents en parallele (Form + Vision YOLOv8s GPU + PDF + Audio), l'`EvidenceStore`, les citations cliquables (`C-01`, `C-05`), le calcul de la franchise (`1850 - 300 = 1550 EUR`) et la lettre generee.
2. **Preuve d'Arbitre Aveugle** : ouvrir le badge `Blind Arbiter Verified` (SHA-256 + snapshot JSON sans aucun chemin de fichier brut) et montrer `test_blind_arbiter_architectural_isolation` (AST + execution sans fichiers).
3. **Cas ambigu (`CLM-SYN-002`) et exclu (`CLM-SYN-004`)** : montrer que l'absence de devis oriente en `human_review` (`C-03`) sans accuser de fraude, et que la panne mecanique est exclue automatiquement (`C-02`).
4. **Cas suspect (`CLM-SYN-003`) & 1-Click Chaos Simulator** : montrer les contradictions temporelles/montants (`fraud_review`, `C-04`, jamais d'accusation automatique), puis declencher en direct *"PDF Prompt Injection"* et *"Force Phantom Citation"* pour montrer le Document Firewall et le validateur 3 niveaux en action.
5. **Tableau de bord Evaluation & LLMOps** : presenter les metriques sur les 80 dossiers holdout, VehiDE YOLOv8s (mAP@50, latence GPU) et LightGBM + SHAP (ROC-AUC, discussion des faux positifs).

## Reponses preparees aux questions de soutenance

- **Quelle partie est deterministe et quelle partie est probabiliste ?**
  - *Deterministe :* l'orchestrateur DAG async, la validation d'entree, la verification JSON Schema Draft 2020-12, les controles de coherence temporelle/montants, le Document Prompt-Injection Firewall, le validateur de citations 3 niveaux, et le fallback local d'arbitrage.
  - *Probabiliste :* la detection visuelle de dommages (YOLOv8s entraine sur VehiDE), la transcription vocale (Faster-Whisper), le scoring tabulaire fraude (LightGBM + SHAP), la recherche dense semantique du RAG hybride (`paraphrase-multilingual-MiniLM-L12-v2`), et la synthese LLM optionnelle via LiteLLM.
- **Comment empechez-vous l'arbitre d'utiliser une piece brute ?**
  - Isolation physique au niveau du module (`backend/app/agents/arbiter.py` n'importe ni `os`, ni `pathlib`, ni `io`, ni `cv2`, ni `pypdf`, ni `open()`), verifiee automatiquement a chaque build par `pytest` (inspection AST + execution sur des references de fichiers supprimes).
- **Comment detectez-vous une citation inventee ?**
  - Par `validate_citations()` a 3 niveaux : Niveau 1 (existence stricte de chaque `ev-*` dans `EvidenceStore` et chaque `C-*` dans le contrat), Niveau 2 (portee minimale obligatoire), Niveau 3 (entailment logique decision <-> clauses). Toute violation est rejetee (`citation_invalid`), regeneree ou escaladee en `human_review`.
- **Quels cas doivent obligatoirement etre transmis a un humain ?**
  - Pieces manquantes (`C-03`), images floues/corrompues (`low_quality`), erreurs d'extraction (`extraction_failed`), contradictions materielles / score de fraude >= 0.50 (`C-04` -> `fraud_review`), tentatives d'injection de prompt PDF, citations invalides (`citation_invalid`), et dossiers hors domaine (`invalid_input`).
- **Qu'avez-vous mesure, et quelles erreurs restent non mesurees ?**
  - *Mesure :* 4/4 cas officiels, 80 cas holdout separes (exactitude decision/routage, F1 fraude, 0% citations fantomes, latence moyenne & p95), 8 perturbations/attaques, 500 photos VehiDE holdout (mAP@50 par classe, latence RTX 4060), et 2 313 dossiers Kaggle fraude holdout (ROC-AUC, PR-AUC, FP/FN, SHAP).
  - *Non mesure (limites honnetes) :* devis reels PDF scannes sans couche texte (necessite OCR), evaluation cout de reparation sur tarifs constructeurs reels (Audatex/Eurotax), et contrats multi-avenants complexes de 80+ pages.
