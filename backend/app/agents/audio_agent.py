"""Audio Statement Specialist Agent — Faster-Whisper transcription + JSON transcript support."""

from __future__ import annotations

import json
import re
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from app.schemas import EvidenceItem, PipelineErrorState


_WHISPER_MODEL: Any = None


def _get_whisper_model():
    global _WHISPER_MODEL
    if _WHISPER_MODEL is None:
        from faster_whisper import WhisperModel

        device = "cpu"
        compute_type = "int8"
        try:
            import torch

            if torch.cuda.is_available():
                device = "cuda"
                compute_type = "float16"
        except Exception:
            pass
        _WHISPER_MODEL = WhisperModel("tiny", device=device, compute_type=compute_type)
    return _WHISPER_MODEL


@dataclass
class AudioAgentOutput:
    evidences: list[EvidenceItem] = field(default_factory=list)
    error_state: PipelineErrorState | None = None
    error_message: str | None = None


def _check_wav_quality(path: Path) -> tuple[bool, float, float]:
    """Return (is_ok, duration_sec, rms_energy)."""
    with wave.open(str(path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate() or 16000
        duration = frames / float(rate)
        raw = wf.readframes(min(frames, rate * 30))
        if not raw:
            return False, 0.0, 0.0
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(samples ** 2))) if len(samples) else 0.0
    is_ok = duration >= 0.5 and rms >= 0.002
    return is_ok, round(duration, 2), round(rms, 5)


def _extract_audio_facts(transcript: str) -> dict[str, Any]:
    lower = transcript.lower()
    date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", transcript)
    amt_match = re.search(r"([0-9]{2,6})\s*(?:eur|euros|€)", lower)

    zones = []
    if any(k in lower for k in ["left", "gauche", "lateral", "portiere", "door"]):
        zones.append("left_side")
    if any(k in lower for k in ["front", "avant", "bumper", "pare-chocs"]):
        zones.append("front")
    if any(k in lower for k in ["rear", "arriere", "back", "coffre"]):
        zones.append("rear")
    if any(k in lower for k in ["engine", "moteur", "mechanical", "panne"]):
        zones.append("engine")

    incident_type = "collision"
    if any(k in lower for k in ["mechanical", "moteur", "engine failure", "panne moteur"]):
        incident_type = "mechanical_failure"
    elif any(k in lower for k in ["theft", "vol", "stolen"]):
        incident_type = "theft"

    return {
        "transcript": transcript.strip(),
        "mentioned_date": date_match.group(1) if date_match else None,
        "mentioned_amount_eur": float(amt_match.group(1)) if amt_match else None,
        "mentioned_zones": zones or ["unspecified"],
        "mentioned_incident_type": incident_type,
    }


def run_audio_agent(audio_paths: list[Path]) -> AudioAgentOutput:
    """Transcribe audio declarations (WAV/MP3/M4A via Faster-Whisper, or JSON transcript)."""
    output = AudioAgentOutput()
    if not audio_paths:
        return output

    for idx, path in enumerate(audio_paths, start=1):
        suffix_id = "" if idx == 1 else f"-{idx}"
        if not path.exists():
            output.error_state = PipelineErrorState.EXTRACTION_FAILED
            output.error_message = f"Audio file not found: {path.name}"
            continue

        ext = path.suffix.lower()
        transcript = ""
        confidence = 0.88
        quality_meta: dict[str, Any] = {}

        try:
            if ext == ".json":
                payload = json.loads(path.read_text(encoding="utf-8"))
                transcript = str(payload.get("transcript", "")).strip()
                confidence = float(payload.get("confidence", 0.90))
                quality_meta = {"mode": "transcript_json", "duration_sec": payload.get("duration_sec", 8.0)}
            else:
                if ext == ".wav":
                    ok, duration, rms = _check_wav_quality(path)
                    quality_meta = {"duration_sec": duration, "rms_energy": rms, "mode": "faster_whisper"}
                    if not ok:
                        output.error_state = PipelineErrorState.LOW_QUALITY
                        output.error_message = (
                            f"Audio '{path.name}' failed quality gate (duration={duration}s, rms={rms})."
                        )
                        output.evidences.append(
                            EvidenceItem(
                                evidence_id=f"ev-audio-low-quality{suffix_id}",
                                source_type="audio",
                                source_ref=path.name,
                                claim=(
                                    f"Enregistrement audio '{path.name}' de qualite insuffisante "
                                    f"(duree={duration}s, signal trop faible)."
                                ),
                                confidence=0.95,
                                attributes={"low_quality": True, **quality_meta},
                            )
                        )
                        continue

                model = _get_whisper_model()
                segments, info = model.transcribe(str(path), beam_size=1)
                seg_list = list(segments)
                transcript = " ".join(s.text.strip() for s in seg_list).strip()
                avg_logprob = (
                    float(np.mean([s.avg_logprob for s in seg_list])) if seg_list else -1.0
                )
                confidence = float(np.clip(np.exp(avg_logprob), 0.35, 0.97))
                quality_meta["language"] = getattr(info, "language", "unknown")
        except Exception as exc:
            output.error_state = PipelineErrorState.EXTRACTION_FAILED
            output.error_message = f"Audio transcription failed for '{path.name}': {exc}"
            output.evidences.append(
                EvidenceItem(
                    evidence_id=f"ev-audio-failed{suffix_id}",
                    source_type="audio",
                    source_ref=path.name,
                    claim=f"Echec de transcription de la declaration audio '{path.name}'.",
                    confidence=0.95,
                    attributes={"extraction_failed": True, "error": str(exc)},
                )
            )
            continue

        if len(transcript) < 8:
            output.error_state = PipelineErrorState.LOW_QUALITY
            output.error_message = f"Audio '{path.name}' produced empty/unintelligible transcript."
            output.evidences.append(
                EvidenceItem(
                    evidence_id=f"ev-audio-unintelligible{suffix_id}",
                    source_type="audio",
                    source_ref=path.name,
                    claim=f"La transcription audio de '{path.name}' est inintelligible ou vide.",
                    confidence=0.92,
                    attributes={"low_quality": True, **quality_meta},
                )
            )
            continue

        facts = _extract_audio_facts(transcript)
        output.evidences.append(
            EvidenceItem(
                evidence_id=f"ev-audio-statement{suffix_id}",
                source_type="audio",
                source_ref=f"{path.name}#transcript",
                claim=f"Declaration vocale transcrite ({path.name}): \"{transcript[:240]}\"",
                confidence=round(confidence, 3),
                attributes={**facts, **quality_meta},
            )
        )

    return output
