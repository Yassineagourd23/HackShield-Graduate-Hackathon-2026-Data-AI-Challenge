"""Download official CC0 Vehicle Claim Fraud and Apache-2.0 VehiDE datasets via kagglehub."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import kagglehub


REPO_ROOT = Path(__file__).resolve().parents[2]
FRAUD_DIR = REPO_ROOT / "data" / "kaggle_fraud"
VEHIDE_DIR = REPO_ROOT / "data" / "vehide"


def download_fraud_dataset() -> Path:
    print("[1/2] Downloading Kaggle CC0 Vehicle Insurance Claim Fraud dataset...")
    src_path = Path(kagglehub.dataset_download("shivamb/vehicle-claim-fraud-detection"))
    FRAUD_DIR.mkdir(parents=True, exist_ok=True)
    for item in src_path.rglob("*.csv"):
        dest = FRAUD_DIR / item.name
        shutil.copy2(item, dest)
        print(f"  Copied {item.name} -> {dest}")
    meta = {"source": "kaggle:shivamb/vehicle-claim-fraud-detection", "license": "CC0", "cache_path": str(src_path)}
    (FRAUD_DIR / "source_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return FRAUD_DIR


def download_vehide_dataset() -> Path:
    print("[2/2] Downloading Kaggle Apache-2.0 VehiDE Vehicle Damage dataset (~2.35 GB)...")
    src_path = Path(kagglehub.dataset_download("hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection"))
    VEHIDE_DIR.mkdir(parents=True, exist_ok=True)
    meta = {
        "source": "kaggle:hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection",
        "license": "Apache 2.0",
        "local_path": str(src_path),
    }
    (VEHIDE_DIR / "vehide_source_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"  VehiDE ready at: {src_path}")
    # Print top-level directory structure for transparency
    for child in sorted(src_path.iterdir()):
        kind = "DIR" if child.is_dir() else f"FILE ({child.stat().st_size / 1e6:.1f} MB)"
        print(f"    - {child.name}: {kind}")
    return src_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["all", "fraud", "vehide"], default="all")
    args = parser.parse_args()

    if args.only in ("all", "fraud"):
        download_fraud_dataset()
    if args.only in ("all", "vehide"):
        download_vehide_dataset()


if __name__ == "__main__":
    main()
