"""Forensic audio signal analysis, waveform extraction, speaker diarization, and preliminary comparison."""

from __future__ import annotations

import logging
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.core.config import get_runtime_prefs, get_settings
from app.services.storage import get_storage

logger = logging.getLogger("recallguard.audio")


def _get_ffmpeg_exe() -> Optional[str]:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def load_audio_mono(file_path: Path, target_sr: int = 16000) -> Tuple[np.ndarray, int]:
    """
    Load an audio/video file as a normalized mono float32 numpy array without altering the original file.
    Falls back to FFmpeg decoding into a temporary WAV when soundfile/librosa cannot decode container formats like m4a/mp4.
    """
    import soundfile as sf

    try:
        data, sr = sf.read(str(file_path), always_2d=False)
        y = np.asarray(data, dtype=np.float32)
        if y.ndim > 1:
            y = np.mean(y, axis=1)
        if sr != target_sr and len(y) > 0:
            import librosa
            y = librosa.resample(y, orig_sr=sr, target_sr=target_sr)
            sr = target_sr
        return y, sr
    except Exception:
        ffmpeg_exe = _get_ffmpeg_exe()
        if not ffmpeg_exe:
            raise RuntimeError("Cannot decode audio format without FFmpeg.")
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            subprocess.run(
                [ffmpeg_exe, "-y", "-i", str(file_path), "-ac", "1", "-ar", str(target_sr), str(tmp_path)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=60,
            )
            data, sr = sf.read(str(tmp_path), always_2d=False)
            y = np.asarray(data, dtype=np.float32)
            return y, sr
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)


def extract_waveform_and_quality(evidence_doc: Dict[str, Any]) -> Dict[str, Any]:
    """
    Compute waveform envelope points and technical audio quality observations.
    All anomalies are strictly labelled as technical observations, never proof of tampering.
    """
    storage = get_storage()
    path = storage.resolve_path(evidence_doc["storage_location"])
    if not path.is_file():
        raise FileNotFoundError("Preserved audio file not found.")

    y, sr = load_audio_mono(path, target_sr=16000)
    duration = round(float(len(y) / sr), 2) if sr > 0 else 0.0

    # Downsample waveform envelope to ~140 bars for clean UI rendering
    num_bars = 140
    waveform: List[Dict[str, float]] = []
    if len(y) > 0:
        chunk_size = max(1, len(y) // num_bars)
        for idx in range(0, len(y), chunk_size):
            chunk = y[idx: idx + chunk_size]
            peak = float(np.max(np.abs(chunk)))
            rms = float(np.sqrt(np.mean(chunk ** 2)))
            t_sec = round(idx / sr, 2)
            waveform.append({"time": t_sec, "peak": round(peak, 4), "rms": round(rms, 4)})
        waveform = waveform[:num_bars]

    # Technical quality metrics
    if len(y) == 0:
        return {
            "evidence_id": evidence_doc["evidence_id"],
            "duration_seconds": 0.0,
            "sample_rate": sr,
            "waveform": [],
            "metrics": {},
            "observations": ["Audio stream contains zero samples."],
            "forensic_note": "Technical observations only; does not establish authenticity or tampering.",
        }

    overall_rms = float(np.sqrt(np.mean(y ** 2)))
    overall_dbfs = round(20 * np.log10(max(overall_rms, 1e-7)), 2)
    peak_amp = float(np.max(np.abs(y)))
    clipping_samples = int(np.sum(np.abs(y) >= 0.99))
    clipping_pct = round((clipping_samples / len(y)) * 100.0, 3)

    # Frame-level energy (100ms frames) for noise floor, silence, and sudden noise shifts
    frame_len = max(1, int(0.1 * sr))
    frames = [y[i: i + frame_len] for i in range(0, len(y), frame_len) if len(y[i: i + frame_len]) > frame_len // 2]
    frame_rms = np.array([float(np.sqrt(np.mean(f ** 2))) for f in frames]) if frames else np.array([overall_rms])
    frame_db = 20 * np.log10(np.maximum(frame_rms, 1e-7))

    noise_floor_db = round(float(np.percentile(frame_db, 15)), 2)
    snr_estimate_db = round(float(np.percentile(frame_db, 90) - noise_floor_db), 2)
    silence_frames = int(np.sum(frame_db < max(-55.0, noise_floor_db + 3.0)))
    silence_ratio_pct = round((silence_frames / max(1, len(frame_db))) * 100.0, 2)

    # Sudden background-level or spectral discontinuities (frame-to-frame jump > 18 dB)
    discontinuities: List[Dict[str, Any]] = []
    if len(frame_db) > 2:
        diffs = np.abs(np.diff(frame_db))
        for i, diff in enumerate(diffs):
            if diff > 18.0:
                discontinuities.append(
                    {
                        "timestamp_sec": round((i + 1) * 0.1, 2),
                        "level_shift_db": round(float(diff), 2),
                        "note": "Abrupt energy transition observed (could reflect pause/resume, microphone bump, or speech onset).",
                    }
                )

    observations: List[str] = [
        f"Duration: {duration:.2f}s | Estimated average level: {overall_dbfs} dBFS | Estimated noise floor: {noise_floor_db} dBFS.",
        f"Estimated speech-to-noise dynamic range: {snr_estimate_db} dB.",
        f"Silence / low-energy frames: {silence_ratio_pct}% of recording.",
    ]
    if clipping_pct > 0.1:
        observations.append(
            f"Clipping observed on {clipping_pct}% of samples (>= 0.99 amplitude), which may reduce speech clarity."
        )
    if discontinuities:
        observations.append(
            f"Detected {len(discontinuities)} abrupt level transition(s) (>18 dB across 100ms). "
            "Technical observation only — NOT proof of audio editing or tampering."
        )

    return {
        "evidence_id": evidence_doc["evidence_id"],
        "duration_seconds": duration,
        "sample_rate": sr,
        "waveform": waveform,
        "metrics": {
            "average_dbfs": overall_dbfs,
            "peak_amplitude": round(peak_amp, 4),
            "noise_floor_dbfs": noise_floor_db,
            "estimated_snr_db": snr_estimate_db,
            "silence_ratio_pct": silence_ratio_pct,
            "clipping_pct": clipping_pct,
            "abrupt_transitions_count": len(discontinuities),
        },
        "discontinuities": discontinuities[:25],
        "observations": observations,
        "forensic_note": (
            "Technical signal observations only. Acoustic discontinuities, silence, or noise shifts "
            "frequently occur naturally (pauses, mic handling, room acoustics) and are NOT proof of tampering."
        ),
    }


def _diarize_with_pyannote(file_path: Path, hf_token: str, model_id: str) -> Optional[List[Dict[str, Any]]]:
    """Attempt genuine Pyannote speaker diarization if optional pyannote.audio + token are configured."""
    if not hf_token:
        return None
    try:
        from pyannote.audio import Pipeline  # type: ignore

        pipeline = Pipeline.from_pretrained(model_id, use_auth_token=hf_token)
        diarization = pipeline(str(file_path))
        segments: List[Dict[str, Any]] = []
        speaker_map: Dict[str, str] = {}
        for turn, _, speaker in diarization.itertracks(yield_label=True):
            if speaker not in speaker_map:
                speaker_map[speaker] = f"Speaker {len(speaker_map) + 1}"
            segments.append(
                {
                    "segment_id": f"SPK-{uuid.uuid4().hex[:8].upper()}",
                    "speaker_label": speaker_map[speaker],
                    "start_time": round(float(turn.start), 2),
                    "end_time": round(float(turn.end), 2),
                    "duration": round(float(turn.end - turn.start), 2),
                    "confidence": "pyannote-diarization",
                    "uncertain": False,
                }
            )
        return segments
    except Exception as exc:
        logger.info("Pyannote diarization unavailable (%s); checking acoustic VAD fallback.", exc)
        return None


def _diarize_with_acoustic_clustering(y: np.ndarray, sr: int) -> Tuple[List[Dict[str, Any]], str]:
    """
    Genuine signal-based speaker diarization using librosa energy VAD + MFCC agglomerative clustering.
    Clearly marks ambiguous/short segments as 'Speaker Uncertain'.
    """
    import librosa
    from sklearn.cluster import AgglomerativeClustering

    if len(y) < sr:
        return (
            [
                {
                    "segment_id": f"SPK-{uuid.uuid4().hex[:8].upper()}",
                    "speaker_label": "Speaker Uncertain",
                    "start_time": 0.0,
                    "end_time": round(len(y) / max(1, sr), 2),
                    "duration": round(len(y) / max(1, sr), 2),
                    "confidence": "insufficient_duration",
                    "uncertain": True,
                }
            ],
            "Acoustic VAD + MFCC Clustering (Insufficient duration for speaker separation)",
        )

    intervals = librosa.effects.split(y, top_db=26, frame_length=2048, hop_length=512)
    # Merge very close speech intervals (< 0.35s gap)
    merged: List[List[int]] = []
    min_gap = int(0.35 * sr)
    for start, end in intervals:
        if (end - start) < int(0.3 * sr):
            continue
        if merged and (start - merged[-1][1]) < min_gap:
            merged[-1][1] = end
        else:
            merged.append([int(start), int(end)])

    if not merged:
        return [], "Acoustic VAD + MFCC Clustering (No speech activity above threshold)"

    features: List[np.ndarray] = []
    valid_spans: List[Tuple[int, int]] = []
    for s, e in merged:
        seg = y[s:e]
        mfcc = librosa.feature.mfcc(y=seg, sr=sr, n_mfcc=13)
        centroid = librosa.feature.spectral_centroid(y=seg, sr=sr)
        vec = np.concatenate([np.mean(mfcc, axis=1), np.std(mfcc, axis=1), [float(np.mean(centroid))]])
        features.append(vec)
        valid_spans.append((s, e))

    n_segs = len(features)
    if n_segs == 1:
        s, e = valid_spans[0]
        return (
            [
                {
                    "segment_id": f"SPK-{uuid.uuid4().hex[:8].upper()}",
                    "speaker_label": "Speaker 1",
                    "start_time": round(s / sr, 2),
                    "end_time": round(e / sr, 2),
                    "duration": round((e - s) / sr, 2),
                    "confidence": "single-segment-acoustic",
                    "uncertain": True,
                }
            ],
            "Acoustic VAD + MFCC Clustering (Single continuous speech region; speaker separation uncertain)",
        )

    X = np.vstack(features)
    X_norm = (X - np.mean(X, axis=0)) / (np.std(X, axis=0) + 1e-6)
    n_clusters = min(3, max(2, n_segs // 2)) if n_segs >= 4 else 2
    clustering = AgglomerativeClustering(n_clusters=n_clusters)
    labels = clustering.fit_predict(X_norm)

    # Compute cluster centroids to flag borderline segments as Speaker Uncertain
    centroids = {c: np.mean(X_norm[labels == c], axis=0) for c in set(labels)}
    label_order: Dict[int, str] = {}
    segments: List[Dict[str, Any]] = []
    for idx, (s, e) in enumerate(valid_spans):
        cid = int(labels[idx])
        if cid not in label_order:
            label_order[cid] = f"Speaker {len(label_order) + 1}"
        dist_own = float(np.linalg.norm(X_norm[idx] - centroids[cid]))
        other_dists = [float(np.linalg.norm(X_norm[idx] - centroids[oc])) for oc in centroids if oc != cid]
        min_other = min(other_dists) if other_dists else dist_own + 1.0
        uncertain = (e - s) < int(0.8 * sr) or (min_other - dist_own) < 0.35

        segments.append(
            {
                "segment_id": f"SPK-{uuid.uuid4().hex[:8].upper()}",
                "speaker_label": "Speaker Uncertain" if uncertain else label_order[cid],
                "start_time": round(s / sr, 2),
                "end_time": round(e / sr, 2),
                "duration": round((e - s) / sr, 2),
                "confidence": "borderline-acoustic-distance" if uncertain else "mfcc-cluster-separation",
                "uncertain": uncertain,
            }
        )

    return segments, "Acoustic VAD + MFCC Spectral Clustering (Preliminary local diarization)"


def run_speaker_diarization(
    evidence_doc: Dict[str, Any],
    transcript_segments: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Run speaker diarization using Pyannote (if configured) or genuine local acoustic VAD/MFCC clustering."""
    prefs = get_runtime_prefs()
    settings = get_settings()
    if prefs.diarization_mode == "disabled":
        return {
            "evidence_id": evidence_doc["evidence_id"],
            "method": "Disabled (Speaker-unassigned transcript mode)",
            "available": False,
            "segments": [],
            "disclaimer": "Speaker diarization is disabled in Settings. Transcript segments remain speaker-unassigned.",
        }

    storage = get_storage()
    path = storage.resolve_path(evidence_doc["storage_location"])
    if not path.is_file():
        raise FileNotFoundError("Preserved audio file not found.")

    segments: Optional[List[Dict[str, Any]]] = None
    method = ""

    if prefs.diarization_mode in ("auto", "pyannote") and settings.HF_DIARIZATION_TOKEN:
        segments = _diarize_with_pyannote(path, settings.HF_DIARIZATION_TOKEN, settings.PYANNOTE_MODEL)
        if segments is not None:
            method = f"Pyannote ({settings.PYANNOTE_MODEL})"

    if segments is None:
        try:
            y, sr = load_audio_mono(path, target_sr=16000)
            segments, method = _diarize_with_acoustic_clustering(y, sr)
        except Exception as exc:
            return {
                "evidence_id": evidence_doc["evidence_id"],
                "method": "Unavailable — Speaker-Unassigned Fallback",
                "available": False,
                "error": str(exc),
                "segments": [],
                "disclaimer": (
                    "Speaker diarization could not be executed for this file. "
                    "Transcript remains speaker-unassigned."
                ),
            }

    # Align available transcript text to each diarized speaker segment by time overlap
    if transcript_segments:
        for seg in segments:
            s_t, e_t = seg["start_time"], seg["end_time"]
            overlapping = [
                ts.get("corrected_text") or ts.get("original_text") or ""
                for ts in transcript_segments
                if float(ts.get("end_time", 0)) >= s_t and float(ts.get("start_time", 0)) <= e_t
            ]
            seg["transcript_excerpt"] = " ".join(t.strip() for t in overlapping if t.strip())

    return {
        "evidence_id": evidence_doc["evidence_id"],
        "method": method,
        "available": True,
        "speaker_count": len({s["speaker_label"] for s in segments if s["speaker_label"] != "Speaker Uncertain"}),
        "segments": segments,
        "disclaimer": (
            "Speaker labels (Speaker 1, Speaker 2, etc.) represent acoustic turn separation only. "
            "RecallGuard CANNOT identify unknown persons by voice, retrieve identity/NADRA records, "
            "or infer personality, honesty, deception, or ethnicity from voice."
        ),
    }


def compare_two_recordings(ev_a: Dict[str, Any], ev_b: Dict[str, Any]) -> Dict[str, Any]:
    """Preliminary technical and acoustic comparison between two audio evidence items."""
    qa = extract_waveform_and_quality(ev_a)
    qb = extract_waveform_and_quality(ev_b)

    storage = get_storage()
    ya, sra = load_audio_mono(storage.resolve_path(ev_a["storage_location"]), target_sr=16000)
    yb, srb = load_audio_mono(storage.resolve_path(ev_b["storage_location"]), target_sr=16000)

    import librosa

    def _speech_profile(y: np.ndarray, sr: int) -> Dict[str, float]:
        if len(y) < sr // 2:
            return {"centroid_hz": 0.0, "zcr": 0.0, "mfcc_mean": 0.0}
        cent = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=sr)))
        zcr = float(np.mean(librosa.feature.zero_crossing_rate(y=y)))
        mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
        return {
            "centroid_hz": round(cent, 1),
            "zcr": round(zcr, 4),
            "mfcc_vector": np.mean(mfcc, axis=1),
        }

    pa = _speech_profile(ya, sra)
    pb = _speech_profile(yb, srb)

    cosine_sim = None
    if isinstance(pa.get("mfcc_vector"), np.ndarray) and isinstance(pb.get("mfcc_vector"), np.ndarray):
        va, vb = pa["mfcc_vector"], pb["mfcc_vector"]
        denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
        if denom > 0:
            cosine_sim = round(float(np.dot(va, vb) / denom), 4)

    ma = qa.get("metrics", {})
    mb = qb.get("metrics", {})
    noise_diff = round(abs(ma.get("noise_floor_dbfs", 0.0) - mb.get("noise_floor_dbfs", 0.0)), 2)

    return {
        "recording_a": {
            "evidence_id": ev_a["evidence_id"],
            "filename": ev_a["original_filename"],
            "duration_seconds": qa["duration_seconds"],
            "metrics": ma,
            "spectral_centroid_hz": pa.get("centroid_hz"),
        },
        "recording_b": {
            "evidence_id": ev_b["evidence_id"],
            "filename": ev_b["original_filename"],
            "duration_seconds": qb["duration_seconds"],
            "metrics": mb,
            "spectral_centroid_hz": pb.get("centroid_hz"),
        },
        "technical_comparison": {
            "duration_difference_sec": round(abs(qa["duration_seconds"] - qb["duration_seconds"]), 2),
            "noise_floor_difference_db": noise_diff,
            "recording_conditions_note": (
                "Comparable background noise floor."
                if noise_diff <= 6.0
                else f"Different background noise environments ({noise_diff} dB floor difference)."
            ),
            "mfcc_spectral_similarity": cosine_sim,
        },
        "preliminary_analytical_notice": (
            "PRELIMINARY ANALYTICAL SUPPORT ONLY: Acoustic similarity or recording-condition comparisons "
            "are NOT conclusive speaker identification and must never be used to claim biometric identity."
        ),
    }
