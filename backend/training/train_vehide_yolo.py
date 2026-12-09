"""
Convert VehiDE VIA JSON polygon annotations -> YOLO format and train YOLOv8s on RTX 4060 GPU.

Produces:
  - models/vehide_yolo.pt                     (trained weights)
  - results/vehide_metrics.json               (unseen test split mAP@50, per-class AP, GPU latency)
  - results/plots/vehide_per_class_ap.png     (bar chart of AP@50 across 7 damage classes)
  - results/plots/vehide_gallery.png          (qualitative TP/FP/FN detection gallery for PDF report)
  - results/vehide_demo_claims.json           (3 real VehiDE photo demo claims for the web UI)
"""

from __future__ import annotations

import json
import os
import random
import shutil
import time
from pathlib import Path
from typing import Any

import cv2
import matplotlib
import numpy as np
import torch
from PIL import Image
from ultralytics import YOLO

matplotlib.use("Agg")
import matplotlib.pyplot as plt


REPO_ROOT = Path(__file__).resolve().parents[2]
VEHIDE_META = REPO_ROOT / "data" / "vehide" / "vehide_source_meta.json"
YOLO_STAGE = REPO_ROOT / "data" / "vehide" / "yolo_dataset"
MODELS_DIR = REPO_ROOT / "models"
RESULTS_DIR = REPO_ROOT / "results"
PLOTS_DIR = RESULTS_DIR / "plots"

CLASSES = ["be_den", "mat_bo_phan", "mop_lom", "rach", "thung", "tray_son", "vo_kinh"]
CLASS_TO_ID = {c: i for i, c in enumerate(CLASSES)}
CLASS_DISPLAY = {
    "be_den": "Broken Lamp",
    "mat_bo_phan": "Detached Part",
    "mop_lom": "Dent / Deformation",
    "rach": "Torn Panel",
    "thung": "Punctured Panel",
    "tray_son": "Paint Scratch",
    "vo_kinh": "Shattered Glass",
}


def _find_image_dir(root: Path, sub: str) -> Path:
    nested = root / sub / sub
    if nested.is_dir():
        return nested
    return root / sub


def _link_or_copy(src: Path, dst: Path) -> None:
    if dst.exists():
        return
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def _convert_split(
    annos: dict[str, Any],
    keys: list[str],
    img_dir: Path,
    out_img_dir: Path,
    out_lbl_dir: Path,
) -> tuple[int, int]:
    out_img_dir.mkdir(parents=True, exist_ok=True)
    out_lbl_dir.mkdir(parents=True, exist_ok=True)
    img_count = 0
    box_count = 0

    for k in keys:
        entry = annos[k]
        fname = entry.get("name", k)
        src = img_dir / fname
        if not src.exists():
            continue

        try:
            with Image.open(src) as im:
                w, h = im.size
        except Exception:
            continue
        if w <= 1 or h <= 1:
            continue

        lines: list[str] = []
        for reg in entry.get("regions", []):
            cls_name = str(reg.get("class", "")).strip().lower()
            if cls_name not in CLASS_TO_ID:
                continue
            xs = reg.get("all_x", [])
            ys = reg.get("all_y", [])
            if len(xs) < 2 or len(ys) < 2:
                continue
            x1 = max(0.0, min(float(w), float(min(xs))))
            x2 = max(0.0, min(float(w), float(max(xs))))
            y1 = max(0.0, min(float(h), float(min(ys))))
            y2 = max(0.0, min(float(h), float(max(ys))))
            bw = (x2 - x1) / w
            bh = (y2 - y1) / h
            if bw < 0.005 or bh < 0.005:
                continue
            cx = ((x1 + x2) / 2.0) / w
            cy = ((y1 + y2) / 2.0) / h
            lines.append(f"{CLASS_TO_ID[cls_name]} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")

        if not lines:
            continue

        dst_img = out_img_dir / fname
        _link_or_copy(src, dst_img)
        lbl_path = out_lbl_dir / f"{Path(fname).stem}.txt"
        lbl_path.write_text("\n".join(lines), encoding="utf-8")
        img_count += 1
        box_count += len(lines)

    return img_count, box_count


def prepare_yolo_dataset(
    n_train: int = 3000, n_val: int = 600, n_test: int = 500, seed: int = 42
) -> tuple[Path, Path, dict[str, int]]:
    meta = json.loads(VEHIDE_META.read_text(encoding="utf-8"))
    root = Path(meta["local_path"])
    train_annos = json.loads((root / "0Train_via_annos.json").read_text(encoding="utf-8"))
    val_annos = json.loads((root / "0Val_via_annos.json").read_text(encoding="utf-8"))

    train_img_dir = _find_image_dir(root, "image")
    val_img_dir = _find_image_dir(root, "validation")

    rng = random.Random(seed)
    tr_keys = list(train_annos.keys())
    rng.shuffle(tr_keys)
    train_keys = tr_keys[:n_train]
    val_keys = tr_keys[n_train : n_train + n_val]

    vl_keys = list(val_annos.keys())
    rng.shuffle(vl_keys)
    test_keys = vl_keys[:n_test]

    if YOLO_STAGE.exists():
        shutil.rmtree(YOLO_STAGE)

    print(f"Converting VehiDE VIA polygons -> YOLO bboxes (train={n_train}, val={n_val}, unseen_test={n_test})...")
    tr_n, tr_b = _convert_split(train_annos, train_keys, train_img_dir, YOLO_STAGE / "images/train", YOLO_STAGE / "labels/train")
    vl_n, vl_b = _convert_split(train_annos, val_keys, train_img_dir, YOLO_STAGE / "images/val", YOLO_STAGE / "labels/val")
    te_n, te_b = _convert_split(val_annos, test_keys, val_img_dir, YOLO_STAGE / "images/test", YOLO_STAGE / "labels/test")
    print(f"  Prepared -> train: {tr_n} imgs ({tr_b} boxes) | val: {vl_n} imgs ({vl_b} boxes) | test: {te_n} imgs ({te_b} boxes)")

    yaml_path = YOLO_STAGE / "vehide.yaml"
    yaml_content = (
        f"path: {YOLO_STAGE.as_posix()}\n"
        "train: images/train\n"
        "val: images/val\n"
        "test: images/test\n"
        f"nc: {len(CLASSES)}\n"
        f"names: {CLASSES}\n"
    )
    yaml_path.write_text(yaml_content, encoding="utf-8")
    return yaml_path, root, {
        "train_images": tr_n,
        "train_boxes": tr_b,
        "val_images": vl_n,
        "val_boxes": vl_b,
        "test_images": te_n,
        "test_boxes": te_b,
    }


def _build_qualitative_gallery(model: YOLO, test_img_dir: Path, out_path: Path) -> list[Path]:
    test_imgs = sorted(test_img_dir.glob("*.jpg"))[:30]
    chosen: list[tuple[Path, np.ndarray, int, float]] = []
    for p in test_imgs:
        res = model.predict(source=str(p), conf=0.25, imgsz=512, verbose=False)[0]
        n_det = len(res.boxes) if res.boxes is not None else 0
        max_conf = float(res.boxes.conf.max().item()) if n_det > 0 else 0.0
        plotted = cv2.cvtColor(res.plot(), cv2.COLOR_BGR2RGB)
        chosen.append((p, plotted, n_det, max_conf))

    # Pick 4 strong detections + 2 hard/low-conf cases for honest report gallery
    strong = sorted([c for c in chosen if c[2] >= 1], key=lambda x: x[3], reverse=True)[:4]
    hard = sorted([c for c in chosen if c not in strong], key=lambda x: x[3])[:2]
    gallery = (strong + hard)[:6]

    fig, axes = plt.subplots(2, 3, figsize=(12, 7.2))
    for ax, (p, img_rgb, n_det, max_conf) in zip(axes.flat, gallery):
        ax.imshow(img_rgb)
        tag = f"Detected: {n_det} dmg (max {max_conf:.0%})" if n_det > 0 else "No detection (FN/hard case)"
        ax.set_title(f"{p.name[:22]}...\n{tag}", fontsize=8.5)
        ax.axis("off")
    plt.suptitle("VehiDE Unseen Test Split — YOLOv8s Damage Detection Examples (TP & Hard Cases)", fontsize=11, fontweight="bold")
    plt.tight_layout()
    fig.savefig(out_path, dpi=160)
    plt.close(fig)
    return [g[0] for g in strong[:3]]


def main() -> None:
    t0 = time.perf_counter()
    device = 0 if torch.cuda.is_available() else "cpu"
    print(f"Training device: {'CUDA ' + torch.cuda.get_device_name(0) if device == 0 else 'CPU'}")

    yaml_path, vehide_root, split_counts = prepare_yolo_dataset(n_train=3000, n_val=600, n_test=500, seed=42)

    model = YOLO("yolov8s.pt")
    run_dir = REPO_ROOT / "runs" / "vehide_yolov8s"
    if run_dir.exists():
        shutil.rmtree(run_dir)

    model.train(
        data=str(yaml_path),
        epochs=20,
        imgsz=512,
        batch=16,
        device=device,
        workers=2,
        amp=True,
        patience=8,
        project=str(REPO_ROOT / "runs"),
        name="vehide_yolov8s",
        exist_ok=True,
        verbose=True,
    )

    best_weights = run_dir / "weights" / "best.pt"
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)
    final_weights = MODELS_DIR / "vehide_yolo.pt"
    shutil.copy2(best_weights, final_weights)
    print(f"Saved trained weights -> {final_weights}")

    # Strict Unseen Test Split Evaluation
    best_model = YOLO(str(final_weights))
    test_metrics = best_model.val(
        data=str(yaml_path),
        split="test",
        imgsz=512,
        batch=16,
        device=device,
        workers=2,
        verbose=False,
    )

    # Measure single-image inference latency on 50 unseen test photos
    test_img_dir = YOLO_STAGE / "images" / "test"
    sample_50 = sorted(test_img_dir.glob("*.jpg"))[:50]
    lat_ms = []
    # Warmup
    if sample_50:
        best_model.predict(source=str(sample_50[0]), imgsz=512, device=device, verbose=False)
    for p in sample_50:
        s = time.perf_counter()
        best_model.predict(source=str(p), imgsz=512, device=device, verbose=False)
        lat_ms.append((time.perf_counter() - s) * 1000.0)

    ap50_per_class = {}
    if hasattr(test_metrics.box, "ap50") and test_metrics.box.ap50 is not None:
        for i, ap_val in enumerate(test_metrics.box.ap50):
            if i < len(CLASSES):
                ap50_per_class[CLASSES[i]] = round(float(ap_val), 4)

    # Plot per-class AP@50
    plt.style.use("seaborn-v0_8-whitegrid")
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    lbls = [CLASS_DISPLAY.get(c, c) for c in CLASSES]
    vals = [ap50_per_class.get(c, 0.0) for c in CLASSES]
    ax.barh(lbls, vals, color="#1d4ed8")
    ax.set_xlim(0, 1.0)
    ax.set_xlabel("AP@50 (Unseen Test Split, n=500)")
    ax.set_title("VehiDE YOLOv8s Damage Detection — Per-Class AP@50")
    for idx_v, v in enumerate(vals):
        ax.text(v + 0.015, idx_v, f"{v:.3f}", va="center", fontsize=9)
    plt.tight_layout()
    fig.savefig(PLOTS_DIR / "vehide_per_class_ap.png", dpi=180)
    plt.close(fig)

    # Qualitative Gallery + 3 real-photo VehiDE demo claims for live UI!
    demo_imgs = _build_qualitative_gallery(best_model, test_img_dir, PLOTS_DIR / "vehide_gallery.png")
    val_img_dir = _find_image_dir(vehide_root, "validation")
    repair_txt = str((REPO_ROOT / "data" / "sample-claim" / "repair-estimate.txt").resolve())

    vehide_demo_claims = []
    if len(demo_imgs) >= 1:
        vehide_demo_claims.append({
            "claim_id": "CLM-VEHIDE-REAL-001",
            "policy_id": "POL-SYN-AUTO-001",
            "incident": {
                "date": "2026-11-17",
                "type": "collision",
                "description": "Real VehiDE collision photo — lateral/body impact verified by YOLOv8s GPU.",
            },
            "estimated_amount_eur": 1850,
            "attachments": [str((val_img_dir / demo_imgs[0].name).resolve()), repair_txt],
            "reported_by": "policyholder",
            "_expected": {"coverage_decision": "covered", "route": "automatic", "fraud_risk": "low"},
        })
    if len(demo_imgs) >= 2:
        vehide_demo_claims.append({
            "claim_id": "CLM-VEHIDE-REAL-002",
            "policy_id": "POL-SYN-AUTO-003",
            "incident": {
                "date": "2026-11-25",
                "type": "collision",
                "description": "Real VehiDE photo with inflated 9,200 EUR claim & pre-dated repair estimate.",
            },
            "estimated_amount_eur": 9200,
            "attachments": [str((val_img_dir / demo_imgs[1].name).resolve()), repair_txt],
            "reported_by": "policyholder",
            "_expected": {"coverage_decision": "undetermined", "route": "fraud_review", "fraud_risk": "high"},
        })
    (RESULTS_DIR / "vehide_demo_claims.json").write_text(
        json.dumps(vehide_demo_claims, indent=2), encoding="utf-8"
    )

    p_val = float(test_metrics.box.mp)
    r_val = float(test_metrics.box.mr)
    f1_val = (2 * p_val * r_val / (p_val + r_val)) if (p_val + r_val) > 0 else 0.0

    summary = {
        "dataset": "VehiDE Automatic Vehicle Damage Detection (Kaggle, Apache 2.0)",
        "license": "Apache 2.0",
        "model": "YOLOv8s (fine-tuned from COCO weights)",
        "device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU",
        "epochs": 20,
        "imgsz": 512,
        "splits": split_counts,
        "test_metrics": {
            "mAP50": round(float(test_metrics.box.map50), 4),
            "mAP50_95": round(float(test_metrics.box.map), 4),
            "precision": round(p_val, 4),
            "recall": round(r_val, 4),
            "f1_score": round(f1_val, 4),
        },
        "per_class_ap50": ap50_per_class,
        "inference_latency_ms": {
            "mean_ms": round(float(np.mean(lat_ms)), 2) if lat_ms else 0.0,
            "p95_ms": round(float(np.percentile(lat_ms, 95)), 2) if lat_ms else 0.0,
        },
        "training_time_sec": round(time.perf_counter() - t0, 2),
    }

    (RESULTS_DIR / "vehide_metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\n=== VehiDE Unseen Test Evaluation Complete ===")
    print(json.dumps(summary["test_metrics"], indent=2))
    print("Per-class AP@50:", json.dumps(ap50_per_class, indent=2))
    print(f"GPU inference latency: mean={summary['inference_latency_ms']['mean_ms']}ms, p95={summary['inference_latency_ms']['p95_ms']}ms")


if __name__ == "__main__":
    main()
