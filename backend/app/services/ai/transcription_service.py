"""Audio transcription & post-processing service using Groq Whisper Large V3 with honest fallback."""

from __future__ import annotations

import logging
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import get_runtime_prefs, get_settings
from app.services.ai.groq_client import AIUnavailableError, transcribe_with_groq_whisper
from app.services.storage import get_storage

logger = logging.getLogger("recallguard.transcription")


def _get_ffmpeg_executable() -> Optional[str]:
    """Locate system ffmpeg or bundled imageio-ffmpeg binary."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def prepare_audio_for_stt(source_path: Path, evidence_id: str) -> tuple[Path, bool]:
    """
    Create a normalized derived 16kHz mono WAV copy if needed without touching original evidence.
    Returns (path_to_send, is_derived).
    """
    ext = source_path.suffix.lower()
    if ext in {".wav", ".mp3", ".m4a"} and source_path.stat().st_size <= 24 * 1024 * 1024:
        return source_path, False

    storage = get_storage()
    derived_name = f"{evidence_id}_stt_16k.wav"
    derived_path = storage.derived_dir / "audio" / derived_name
    derived_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = _get_ffmpeg_executable()
    if not ffmpeg_exe:
        return source_path, False
    try:
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-i",
                str(source_path),
                "-ac",
                "1",
                "-ar",
                "16000",
                str(derived_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )
        return derived_path, True
    except Exception as exc:
        logger.warning("FFmpeg conversion skipped (%s); using original path read-only.", exc)
        return source_path, False


async def run_transcription_pipeline(
    *,
    evidence_doc: Dict[str, Any],
    language: Optional[str] = "auto",
    prompt: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Execute Groq Whisper Large V3 transcription on preserved audio evidence.
    Never modifies the original evidence file. Clearly distinguishes AI output from offline fallback.
    """
    storage = get_storage()
    source_path = storage.resolve_path(evidence_doc["storage_location"])
    if not source_path.is_file():
        raise FileNotFoundError(f"Preserved evidence file not found for {evidence_doc['evidence_id']}.")

    stt_path, used_derived = prepare_audio_for_stt(source_path, evidence_doc["evidence_id"])
    prefs = get_runtime_prefs()
    settings = get_settings()
    model_used = prefs.groq_stt_model or settings.GROQ_STT_MODEL

    try:
        raw = await transcribe_with_groq_whisper(stt_path, language=language, prompt=prompt)
        detected_lang = raw.get("language") or (language if language != "auto" else "unknown")
        raw_segments = raw.get("segments") or []
        raw_words = raw.get("words") or []

        segments: List[Dict[str, Any]] = []
        if raw_segments:
            for idx, seg in enumerate(raw_segments):
                seg_start = float(seg.get("start", 0.0))
                seg_end = float(seg.get("end", seg_start))
                seg_words = [
                    w for w in raw_words
                    if float(w.get("start", -1)) >= seg_start - 0.05
                    and float(w.get("end", 1e9)) <= seg_end + 0.05
                ] if raw_words else []
                segments.append(
                    {
                        "segment_id": f"SEG-{uuid.uuid4().hex[:8].upper()}",
                        "index": idx,
                        "start_time": round(seg_start, 2),
                        "end_time": round(seg_end, 2),
                        "speaker_label": "Speaker Unassigned",
                        "original_text": str(seg.get("text", "")).strip(),
                        "corrected_text": str(seg.get("text", "")).strip(),
                        "words": seg_words,
                        "has_word_timestamps": bool(seg_words),
                        "uncertain_words": [],
                        "annotation": "",
                        "evidence_refs": [evidence_doc["evidence_id"]],
                    }
                )
        else:
            text_full = str(raw.get("text", "")).strip()
            segments.append(
                {
                    "segment_id": f"SEG-{uuid.uuid4().hex[:8].upper()}",
                    "index": 0,
                    "start_time": 0.0,
                    "end_time": float(raw.get("duration", 0.0) or 0.0),
                    "speaker_label": "Speaker Unassigned",
                    "original_text": text_full,
                    "corrected_text": text_full,
                    "words": raw_words,
                    "has_word_timestamps": bool(raw_words),
                    "uncertain_words": [],
                    "annotation": "",
                    "evidence_refs": [evidence_doc["evidence_id"]],
                }
            )

        return {
            "provider": f"GroqCloud Whisper ({model_used})",
            "is_fallback": False,
            "fallback_reason": None,
            "external_ai_used": True,
            "used_derived_audio": used_derived,
            "language": detected_lang,
            "duration": raw.get("duration"),
            "word_timestamps_available": bool(raw_words),
            "original_text": str(raw.get("text", "")).strip()
            or "\n".join(s["original_text"] for s in segments),
            "segments": segments,
            "warning": (
                "AI-GENERATED DERIVATIVE: Automated speech recognition (including Urdu, Punjabi, "
                "English, or mixed-language audio) may contain transcription errors and MUST be "
                "verified by a human analyst against the preserved original recording."
            ),
        }
    except AIUnavailableError as exc:
        logger.info("Whisper transcription unavailable (%s): %s", exc.reason, exc.message)
        return {
            "provider": "Offline Fallback — No Automated Speech Recognition Performed",
            "is_fallback": True,
            "fallback_reason": exc.message,
            "fallback_code": exc.reason,
            "external_ai_used": False,
            "used_derived_audio": used_derived,
            "language": language if language and language != "auto" else "unknown",
            "duration": None,
            "word_timestamps_available": False,
            "original_text": "",
            "segments": [
                {
                    "segment_id": f"SEG-{uuid.uuid4().hex[:8].upper()}",
                    "index": 0,
                    "start_time": 0.0,
                    "end_time": 0.0,
                    "speaker_label": "Speaker Unassigned",
                    "original_text": "[OFFLINE FALLBACK: Groq Whisper transcription unavailable. Enter manual verbatim transcript in the working copy editor below.]",
                    "corrected_text": "",
                    "words": [],
                    "has_word_timestamps": False,
                    "uncertain_words": [],
                    "annotation": f"Fallback triggered: {exc.message}",
                    "evidence_refs": [evidence_doc["evidence_id"]],
                }
            ],
            "warning": (
                f"OFFLINE FALLBACK ACTIVE ({exc.reason}): {exc.message} "
                "RecallGuard will NOT fabricate speech-to-text output. You may manually transcribe segments below."
            ),
        }
