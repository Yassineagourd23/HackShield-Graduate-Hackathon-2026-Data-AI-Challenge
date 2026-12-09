"""Application configuration loaded from environment (.env) with safe local defaults."""

from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Optional LLM provider via LiteLLM (empty => local deterministic + ML mode)
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: float = 20.0

    # Optional external persistence & observability
    supabase_url: str = ""
    supabase_anon_key: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = ""

    # Paths
    repo_root: Path = REPO_ROOT
    contracts_schema_path: Path = REPO_ROOT / "contracts" / "evidence-store.schema.json"
    synthetic_data_dir: Path = REPO_ROOT / "data" / "synthetic-dataset"
    sample_claim_dir: Path = REPO_ROOT / "data" / "sample-claim"
    vehide_dir: Path = REPO_ROOT / "data" / "vehide"
    kaggle_fraud_dir: Path = REPO_ROOT / "data" / "kaggle_fraud"
    models_dir: Path = REPO_ROOT / "models"
    results_dir: Path = REPO_ROOT / "results"
    sqlite_db_path: Path = REPO_ROOT / "backend" / "vericlaim.db"

    # Fraud & quality thresholds
    fraud_review_threshold: float = 0.50
    human_review_confidence_threshold: float = 0.72
    image_blur_laplacian_threshold: float = 45.0
    amount_mismatch_ratio_threshold: float = 0.35

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key.strip() and self.llm_model.strip())

    @property
    def supabase_enabled(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_anon_key.strip())

    @property
    def langfuse_enabled(self) -> bool:
        return bool(self.langfuse_public_key.strip() and self.langfuse_secret_key.strip())


settings = Settings()
