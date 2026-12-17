r"""
STT Benchmark: Scicom Tiny-Malaysian-STT-Transducer vs. Tiny-Malaysian-STT-CTC
vs. faster-whisper baseline (matching ai-service/.env).

Usage:
    tests\.venv_stt_bench\Scripts\python.exe tests\benchmark_stt_models.py

Supports dropping additional .wav files (with optional matching .txt ground truth)
into tests/stt_dummy_audio/.
"""

import argparse
import gc
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
TESTS_DIR = Path(__file__).resolve().parent
AUDIO_DIR = TESTS_DIR / "stt_dummy_audio"
OUTPUT_DIR = TESTS_DIR / "stt_benchmark_outputs"
CACHE_DIR = TESTS_DIR / ".cache_stt_bench"
REPORT_PATH = TESTS_DIR / "stt_benchmark_report.md"
AI_SERVICE_ENV = ROOT_DIR / "ai-service" / ".env"
AI_SERVICE_PYTHON = ROOT_DIR / "ai-service" / "venv" / "Scripts" / "python.exe"
BENCH_PYTHON = TESTS_DIR / ".venv_stt_bench" / "Scripts" / "python.exe"

SILERO_VAD_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"
)
OLLAMA_BASE_URL = "http://127.0.0.1:11434"
RSI_BASE_URL = "http://127.0.0.1:8002"

ENGINES = [
    {
        "id": "faster_whisper",
        "label": "faster-whisper (small / cuda / int8_float16)",
        "python": str(AI_SERVICE_PYTHON),
    },
    {
        "id": "scicom_transducer",
        "label": "Scicom-intl/Tiny-Malaysian-STT-Transducer (sherpa-onnx int8 CPU + Silero VAD)",
        "python": str(BENCH_PYTHON),
    },
    {
        "id": "scicom_ctc",
        "label": "Scicom-intl/Tiny-Malaysian-STT-CTC (sherpa-onnx int8 CPU + Silero VAD)",
        "python": str(BENCH_PYTHON),
    },
]


def parse_env_file(path: Path) -> Dict[str, str]:
    env: Dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def format_vtt_timestamp(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours = ms_total // 3_600_000
    rem = ms_total % 3_600_000
    minutes = rem // 60_000
    rem %= 60_000
    secs = rem // 1000
    ms = rem % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"


def build_vtt(cues: List[Tuple[float, float, str]]) -> str:
    lines = ["WEBVTT", ""]
    idx = 1
    for start, end, text in cues:
        clean = " ".join(text.strip().split())
        if not clean:
            continue
        lines.append(str(idx))
        lines.append(f"{format_vtt_timestamp(start)} --> {format_vtt_timestamp(end)}")
        lines.append(clean)
        lines.append("")
        idx += 1
    return "\n".join(lines)


def get_wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def get_gpu_vram_used_mb() -> float:
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=memory.used",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        )
        return float(out.strip().splitlines()[0].strip())
    except Exception:
        return 0.0


def unload_ollama(env_cfg: Dict[str, str]) -> None:
    """Unload any running Ollama models to free 4GB RTX 3050 VRAM."""
    import requests

    base = env_cfg.get("OLLAMA_BASE_URL", OLLAMA_BASE_URL).replace(
        "localhost", "127.0.0.1"
    )
    models_to_unload = set()
    if env_cfg.get("OLLAMA_MODEL"):
        models_to_unload.add(env_cfg["OLLAMA_MODEL"])
    try:
        r = requests.get(f"{base}/api/ps", timeout=2)
        if r.ok:
            for m in r.json().get("models", []):
                if m.get("name"):
                    models_to_unload.add(m["name"])
    except Exception:
        return

    for model_name in models_to_unload:
        try:
            requests.post(
                f"{base}/api/generate",
                json={"model": model_name, "keep_alive": 0},
                timeout=5,
            )
            print(f"[VRAM Guardrail] Unloaded Ollama model: {model_name}")
        except Exception:
            pass
    time.sleep(0.5)


def ensure_silero_vad() -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    vad_path = CACHE_DIR / "silero_vad.onnx"
    if not vad_path.exists() or vad_path.stat().st_size < 100_000:
        print(f"[Download] Downloading silero_vad.onnx -> {vad_path}")
        urllib.request.urlretrieve(SILERO_VAD_URL, str(vad_path))
    return vad_path


# ---------------------------------------------------------------------------
# Worker Implementations (run inside isolated subprocesses)
# ---------------------------------------------------------------------------


def worker_faster_whisper(audio_files: List[Path], out_dir: Path) -> Dict[str, Any]:
    # Register NVIDIA CUDA DLL directories from venv site-packages (Windows)
    site_pkgs = Path(sys.executable).resolve().parent.parent / "Lib" / "site-packages" / "nvidia"
    if site_pkgs.exists():
        extra_paths = []
        for bin_dir in site_pkgs.glob("*/bin"):
            if bin_dir.is_dir():
                extra_paths.append(str(bin_dir))
                if hasattr(os, "add_dll_directory"):
                    os.add_dll_directory(str(bin_dir))
        if extra_paths:
            os.environ["PATH"] = os.pathsep.join(extra_paths) + os.pathsep + os.environ.get("PATH", "")

    import numpy as np
    import psutil
    from faster_whisper import WhisperModel

    env_cfg = parse_env_file(AI_SERVICE_ENV)
    model_size = env_cfg.get("WHISPER_MODEL_SIZE", "small")
    device = env_cfg.get("WHISPER_DEVICE", "cuda")
    compute_type = env_cfg.get("WHISPER_COMPUTE_TYPE", "int8_float16")

    proc = psutil.Process(os.getpid())
    peak_ram_mb = proc.memory_info().rss / (1024 * 1024)
    vram_before = get_gpu_vram_used_mb()

    t_load0 = time.perf_counter()
    model = WhisperModel(model_size, device=device, compute_type=compute_type)
    load_time = time.perf_counter() - t_load0

    peak_ram_mb = max(peak_ram_mb, proc.memory_info().rss / (1024 * 1024))
    peak_vram_mb = max(vram_before, get_gpu_vram_used_mb())

    results = []
    out_dir.mkdir(parents=True, exist_ok=True)

    for wav_path in audio_files:
        dur = get_wav_duration(wav_path)
        with wave.open(str(wav_path), "rb") as wf:
            raw_frames = wf.readframes(wf.getnframes())
            audio_np = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0
        t0 = time.perf_counter()
        segments, info = model.transcribe(
            audio_np,
            task="transcribe",
            language="ms",
            beam_size=5,
            condition_on_previous_text=False,
            vad_filter=True,
        )
        cues: List[Tuple[float, float, str]] = []
        texts: List[str] = []
        for seg in segments:
            cues.append((seg.start, seg.end, seg.text))
            texts.append(seg.text.strip())
        latency = time.perf_counter() - t0

        peak_ram_mb = max(peak_ram_mb, proc.memory_info().rss / (1024 * 1024))
        peak_vram_mb = max(peak_vram_mb, get_gpu_vram_used_mb())

        vtt_text = build_vtt(cues)
        vtt_path = out_dir / f"{wav_path.stem}.vtt"
        vtt_path.write_text(vtt_text, encoding="utf-8")

        results.append(
            {
                "audio": wav_path.name,
                "stem": wav_path.stem,
                "duration_s": round(dur, 2),
                "latency_s": round(latency, 3),
                "rtf": round(latency / dur, 4) if dur > 0 else 0.0,
                "text": " ".join(t for t in texts if t),
                "vtt_path": str(vtt_path),
                "num_cues": len(cues),
                "detected_lang": getattr(info, "language", "unknown"),
            }
        )

    # Strict VRAM cleanup
    del model
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass

    return {
        "engine": "faster_whisper",
        "config": {
            "model_size": model_size,
            "device": device,
            "compute_type": compute_type,
        },
        "load_time_s": round(load_time, 3),
        "peak_ram_mb": round(peak_ram_mb, 1),
        "peak_vram_mb": round(peak_vram_mb, 1),
        "vram_delta_mb": round(max(0.0, peak_vram_mb - vram_before), 1),
        "files": results,
    }


def transcribe_with_silero_vad(
    recognizer: Any, vad_model_path: Path, wav_path: Path
) -> Tuple[List[Tuple[float, float, str]], List[str]]:
    import numpy as np
    import sherpa_onnx
    import soundfile as sf

    samples, sr = sf.read(str(wav_path), dtype="float32")
    if samples.ndim > 1:
        samples = samples[:, 0]
    if sr != 16000:
        raise ValueError(f"Expected 16kHz audio, got {sr}Hz for {wav_path}")

    vad_config = sherpa_onnx.VadModelConfig()
    vad_config.silero_vad.model = str(vad_model_path)
    vad_config.silero_vad.threshold = 0.5
    vad_config.silero_vad.min_silence_duration = 0.35
    vad_config.silero_vad.min_speech_duration = 0.25
    vad_config.silero_vad.max_speech_duration = 15.0
    vad_config.sample_rate = 16000

    window_size = vad_config.silero_vad.window_size
    vad = sherpa_onnx.VoiceActivityDetector(vad_config, buffer_size_in_seconds=120)

    cues: List[Tuple[float, float, str]] = []
    texts: List[str] = []

    offset = 0
    n = len(samples)
    while offset < n:
        chunk = samples[offset : offset + window_size]
        if len(chunk) < window_size:
            chunk = np.pad(chunk, (0, window_size - len(chunk)))
        vad.accept_waveform(chunk)
        offset += window_size

        while not vad.empty():
            seg = vad.front
            start_s = seg.start / 16000.0
            end_s = (seg.start + len(seg.samples)) / 16000.0
            stream = recognizer.create_stream()
            stream.accept_waveform(16000, seg.samples)
            recognizer.decode_stream(stream)
            txt = stream.result.text.strip()
            if txt:
                cues.append((start_s, end_s, txt))
                texts.append(txt)
            vad.pop()

    vad.flush()
    while not vad.empty():
        seg = vad.front
        start_s = seg.start / 16000.0
        end_s = (seg.start + len(seg.samples)) / 16000.0
        stream = recognizer.create_stream()
        stream.accept_waveform(16000, seg.samples)
        recognizer.decode_stream(stream)
        txt = stream.result.text.strip()
        if txt:
            cues.append((start_s, end_s, txt))
            texts.append(txt)
        vad.pop()

    # Fallback if VAD produced no segments
    if not cues:
        stream = recognizer.create_stream()
        stream.accept_waveform(16000, samples)
        recognizer.decode_stream(stream)
        txt = stream.result.text.strip()
        if txt:
            cues.append((0.0, len(samples) / 16000.0, txt))
            texts.append(txt)

    return cues, texts


def worker_scicom(engine_id: str, audio_files: List[Path], out_dir: Path) -> Dict[str, Any]:
    import psutil
    import sherpa_onnx
    from huggingface_hub import snapshot_download

    proc = psutil.Process(os.getpid())
    peak_ram_mb = proc.memory_info().rss / (1024 * 1024)
    vram_before = get_gpu_vram_used_mb()
    vad_path = ensure_silero_vad()

    t_load0 = time.perf_counter()
    if engine_id == "scicom_transducer":
        repo_id = "Scicom-intl/Tiny-Malaysian-STT-Transducer"
        model_dir = snapshot_download(
            repo_id,
            allow_patterns=[
                "encoder.int8.onnx",
                "decoder.int8.onnx",
                "joiner.int8.onnx",
                "tokens.txt",
            ],
        )
        recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=os.path.join(model_dir, "encoder.int8.onnx"),
            decoder=os.path.join(model_dir, "decoder.int8.onnx"),
            joiner=os.path.join(model_dir, "joiner.int8.onnx"),
            tokens=os.path.join(model_dir, "tokens.txt"),
            num_threads=4,
            sample_rate=16000,
            feature_dim=80,
            decoding_method="greedy_search",
            provider="cpu",
        )
    elif engine_id == "scicom_ctc":
        repo_id = "Scicom-intl/Tiny-Malaysian-STT-CTC"
        model_dir = snapshot_download(
            repo_id,
            allow_patterns=["model.int8.onnx", "tokens.txt"],
        )
        recognizer = sherpa_onnx.OfflineRecognizer.from_zipformer_ctc(
            model=os.path.join(model_dir, "model.int8.onnx"),
            tokens=os.path.join(model_dir, "tokens.txt"),
            num_threads=4,
            sample_rate=16000,
            feature_dim=80,
            provider="cpu",
        )
    else:
        raise ValueError(f"Unknown Scicom engine: {engine_id}")

    load_time = time.perf_counter() - t_load0
    peak_ram_mb = max(peak_ram_mb, proc.memory_info().rss / (1024 * 1024))

    results = []
    out_dir.mkdir(parents=True, exist_ok=True)

    for wav_path in audio_files:
        dur = get_wav_duration(wav_path)
        t0 = time.perf_counter()
        cues, texts = transcribe_with_silero_vad(recognizer, vad_path, wav_path)
        latency = time.perf_counter() - t0

        peak_ram_mb = max(peak_ram_mb, proc.memory_info().rss / (1024 * 1024))

        vtt_text = build_vtt(cues)
        vtt_path = out_dir / f"{wav_path.stem}.vtt"
        vtt_path.write_text(vtt_text, encoding="utf-8")

        results.append(
            {
                "audio": wav_path.name,
                "stem": wav_path.stem,
                "duration_s": round(dur, 2),
                "latency_s": round(latency, 3),
                "rtf": round(latency / dur, 4) if dur > 0 else 0.0,
                "text": " ".join(t for t in texts if t),
                "vtt_path": str(vtt_path),
                "num_cues": len(cues),
            }
        )

    del recognizer
    gc.collect()
    peak_vram_mb = get_gpu_vram_used_mb()

    return {
        "engine": engine_id,
        "config": {
            "repo_id": repo_id,
            "runtime": "sherpa-onnx (CPU, 4 threads, int8) + Silero VAD",
        },
        "load_time_s": round(load_time, 3),
        "peak_ram_mb": round(peak_ram_mb, 1),
        "peak_vram_mb": round(peak_vram_mb, 1),
        "vram_delta_mb": round(max(0.0, peak_vram_mb - vram_before), 1),
        "files": results,
    }


# ---------------------------------------------------------------------------
# Coordinator: Metrics, RSI Check, and Markdown Report
# ---------------------------------------------------------------------------


def normalize_for_wer(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def compute_wer_cer(ref: str, hyp: str) -> Tuple[float, float]:
    import jiwer

    r = normalize_for_wer(ref)
    h = normalize_for_wer(hyp)
    if not r:
        return 0.0, 0.0
    if not h:
        return 1.0, 1.0
    return float(jiwer.wer(r, h)), float(jiwer.cer(r, h))


def check_rsi_service() -> bool:
    import requests

    try:
        r = requests.get(f"{RSI_BASE_URL}/health", timeout=2)
        return r.ok
    except Exception:
        return False


def run_rsi_normalize_vtt(vtt_content: str) -> Optional[Dict[str, Any]]:
    import requests

    try:
        r = requests.post(
            f"{RSI_BASE_URL}/api/v1/rsi/normalize",
            json={"text": vtt_content, "format": "vtt", "return_applied": True},
            timeout=10,
        )
        if r.ok:
            data = r.json()
            return {
                "applied_count": len(data.get("applied_rules", [])),
                "suggestions_count": len(data.get("suggestions", [])),
                "latency_ms": round(float(data.get("latency_ms", 0.0)), 2),
                "applied_rules": data.get("applied_rules", []),
            }
    except Exception:
        pass
    return None


def run_engine_subprocess(engine: Dict[str, str], audio_files: List[Path]) -> Dict[str, Any]:
    out_dir = OUTPUT_DIR / engine["id"]
    result_json = CACHE_DIR / f"result_{engine['id']}.json"
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if result_json.exists():
        result_json.unlink()

    # Poll VRAM during subprocess execution to capture true peak VRAM
    peak_vram_observed = [get_gpu_vram_used_mb()]
    stop_evt = threading.Event()

    def vram_poller() -> None:
        while not stop_evt.is_set():
            v = get_gpu_vram_used_mb()
            if v > peak_vram_observed[0]:
                peak_vram_observed[0] = v
            time.sleep(0.25)

    poller = threading.Thread(target=vram_poller, daemon=True)
    poller.start()

    cmd = [
        engine["python"],
        str(Path(__file__).resolve()),
        "--worker",
        engine["id"],
        "--out-dir",
        str(out_dir),
        "--result-json",
        str(result_json),
    ] + [str(p) for p in audio_files]

    print(f"\n=== Running {engine['label']} ===")
    proc = subprocess.run(cmd, capture_output=False)
    stop_evt.set()
    poller.join(timeout=2)

    if proc.returncode != 0 or not result_json.exists():
        raise RuntimeError(
            f"Worker {engine['id']} failed with exit code {proc.returncode}"
        )

    data = json.loads(result_json.read_text(encoding="utf-8"))
    data["peak_vram_mb"] = round(
        max(float(data.get("peak_vram_mb", 0.0)), peak_vram_observed[0]), 1
    )
    return data


def generate_report(
    all_runs: List[Dict[str, Any]],
    ground_truths: Dict[str, str],
    rsi_online: bool,
) -> str:
    lines: List[str] = []
    lines.append("# Malaysian STT Benchmark Report")
    lines.append("")
    lines.append("## 1. Benchmark Setup & Hardware")
    lines.append("- **GPU:** NVIDIA GeForce RTX 3050 Ti Laptop GPU (4GB VRAM)")
    lines.append("- **VRAM Guardrail:** Ollama unloaded (`keep_alive: 0`) before GPU inference; each engine executed in an isolated subprocess with explicit `del model`, `gc.collect()`, and `torch.cuda.empty_cache()` cleanup.")
    lines.append("- **Models Compared:**")
    lines.append("  1. **Baseline (`faster-whisper`):** `small`, `cuda`, `int8_float16` (matching `ai-service/.env`)")
    lines.append("  2. **Scicom Transducer:** `Scicom-intl/Tiny-Malaysian-STT-Transducer` (`sherpa-onnx` int8 ONNX on CPU, 4 threads + Silero VAD for WebVTT segmentation)")
    lines.append("  3. **Scicom CTC:** `Scicom-intl/Tiny-Malaysian-STT-CTC` (`sherpa-onnx` int8 ONNX on CPU, 4 threads + Silero VAD for WebVTT segmentation)")
    lines.append(f"- **RSI Service (`http://127.0.0.1:8002`):** {'Online (checked `/api/v1/rsi/normalize` on generated `.vtt` outputs)' if rsi_online else 'Offline (skipped)'}")
    lines.append("")
    lines.append("> **Note on `loghat_01.wav`:** All 3 test audio files (`formal_malay_01.wav`, `manglish_01.wav`, `loghat_01.wav`) are **synthetic TTS** generated via `edge-tts` (`ms-MY-OsmanNeural` & `ms-MY-YasminNeural`). In particular, `loghat_01.wav` uses standard Malaysian TTS voices reading Utara/Kelantan dialect vocabulary (*hang, pi, takdan, dok, demo, kawe, ayor*) rather than native dialect prosody/accent — treat `loghat_01` results as a synthetic vocabulary baseline until replaced with real human dialect recordings in `tests/stt_dummy_audio/`.")
    lines.append("")

    # Aggregate table
    lines.append("## 2. Aggregate Summary (Raw STT)")
    lines.append("")
    lines.append("| Engine | Model Load (s) | Avg Latency (s) | Avg RTF | Peak VRAM (MB) | Peak RAM (MB) | Avg WER (%) | Avg CER (%) | Total RSI Fixes |")
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")

    engine_avgs: Dict[str, Dict[str, float]] = {}
    for run in all_runs:
        files = run["files"]
        avg_lat = sum(f["latency_s"] for f in files) / len(files)
        avg_rtf = sum(f["rtf"] for f in files) / len(files)
        wers = [f["wer"] for f in files if f.get("wer") is not None]
        cers = [f["cer"] for f in files if f.get("cer") is not None]
        avg_wer = (sum(wers) / len(wers) * 100.0) if wers else float("nan")
        avg_cer = (sum(cers) / len(cers) * 100.0) if cers else float("nan")
        total_rsi = sum(
            (f.get("rsi", {}) or {}).get("applied_count", 0) for f in files
        )
        engine_avgs[run["engine"]] = {
            "avg_lat": avg_lat,
            "avg_rtf": avg_rtf,
            "avg_wer": avg_wer,
            "avg_cer": avg_cer,
            "peak_vram": run["peak_vram_mb"],
            "peak_ram": run["peak_ram_mb"],
            "total_rsi": total_rsi,
        }
        wer_str = f"{avg_wer:.2f}%" if wers else "N/A"
        cer_str = f"{avg_cer:.2f}%" if cers else "N/A"
        rsi_str = str(total_rsi) if rsi_online else "N/A"
        lines.append(
            f"| `{run['engine']}` | {run['load_time_s']:.2f} | {avg_lat:.2f} | {avg_rtf:.4f} | {run['peak_vram_mb']:.1f} | {run['peak_ram_mb']:.1f} | {wer_str} | {cer_str} | {rsi_str} |"
        )
    lines.append("")

    # Per-file table
    lines.append("## 3. Per-File Breakdown (Raw STT)")
    lines.append("")
    lines.append("| Audio File | Duration (s) | Engine | Latency (s) | RTF | WER (%) | CER (%) | VTT Cues | RSI Fixes |")
    lines.append("| :--- | ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: |")

    stems = [f["stem"] for f in all_runs[0]["files"]]
    for stem in stems:
        for run in all_runs:
            f = next(x for x in run["files"] if x["stem"] == stem)
            wer_s = f"{f['wer']*100:.2f}%" if f.get("wer") is not None else "N/A"
            cer_s = f"{f['cer']*100:.2f}%" if f.get("cer") is not None else "N/A"
            rsi_s = (
                str((f.get("rsi") or {}).get("applied_count", 0))
                if rsi_online
                else "N/A"
            )
            lines.append(
                f"| `{f['audio']}` | {f['duration_s']:.2f} | `{run['engine']}` | {f['latency_s']:.2f} | {f['rtf']:.4f} | {wer_s} | {cer_s} | {f['num_cues']} | {rsi_s} |"
            )
    lines.append("")

    # Side-by-side transcript excerpts
    lines.append("## 4. Side-by-Side Transcript Excerpts")
    lines.append("")
    for stem in stems:
        lines.append(f"### `{stem}.wav`")
        gt = ground_truths.get(stem, "(no ground truth)")
        lines.append(f"- **Ground Truth:** {gt}")
        for run in all_runs:
            f = next(x for x in run["files"] if x["stem"] == stem)
            lines.append(f"- **`{run['engine']}`:** {f['text']}")
        lines.append("")

    # Recommendation for Luqman
    lines.append("## 5. Recommendation for Luqman")
    lines.append("")
    fw = engine_avgs["faster_whisper"]
    st = engine_avgs["scicom_transducer"]
    sc = engine_avgs["scicom_ctc"]
    best_wer_engine = min(
        [("faster_whisper", fw["avg_wer"]), ("scicom_transducer", st["avg_wer"]), ("scicom_ctc", sc["avg_wer"])],
        key=lambda x: x[1],
    )[0]
    fastest_engine = min(
        [("faster_whisper", fw["avg_rtf"]), ("scicom_transducer", st["avg_rtf"]), ("scicom_ctc", sc["avg_rtf"])],
        key=lambda x: x[1],
    )[0]

    lines.append(f"- **Accuracy Winner (Raw WER):** `{best_wer_engine}` (Avg WER: `{engine_avgs[best_wer_engine]['avg_wer']:.2f}%`, Avg CER: `{engine_avgs[best_wer_engine]['avg_cer']:.2f}%`).")
    lines.append(f"- **Speed Winner (RTF):** `{fastest_engine}` (Avg RTF: `{engine_avgs[fastest_engine]['avg_rtf']:.4f}`).")
    lines.append(f"- **4GB VRAM Fit:** Both Scicom models run entirely on **CPU (`sherpa-onnx` int8, ~{st['peak_ram']:.0f}–{sc['peak_ram']:.0f} MB RAM, 0 MB extra VRAM)**, meaning **Ollama (`qwen3:4b`) never needs to be unloaded** during transcription! By contrast, `faster-whisper` (`small`, `cuda`) consumes GPU VRAM (peak `{fw['peak_vram']:.0f} MB` total system VRAM) and requires strict Ollama unload/reload orchestration.")
    lines.append("- **Practical Next Step:**")
    lines.append("  1. If `scicom_transducer` matches or beats `faster-whisper` on accuracy while using 0 MB VRAM, it is a strong candidate as the default local ASR backend (paired with Silero VAD for WebVTT cue generation and `rsi-service` for post-normalization).")
    lines.append("  2. Drop 1–2 real Malaysian human voice recordings (especially natural Manglish and Utara/Kelantan loghat) into `tests/stt_dummy_audio/` and re-run `tests/benchmark_stt_models.py` to validate on real acoustic conditions before switching production `ai-service`.")
    lines.append("")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", choices=["faster_whisper", "scicom_transducer", "scicom_ctc"])
    parser.add_argument("--out-dir", type=str)
    parser.add_argument("--result-json", type=str)
    parser.add_argument("audio_files", nargs="*")
    args = parser.parse_args()

    # Worker mode
    if args.worker:
        wavs = [Path(p) for p in args.audio_files]
        out_dir = Path(args.out_dir)
        if args.worker == "faster_whisper":
            res = worker_faster_whisper(wavs, out_dir)
        else:
            res = worker_scicom(args.worker, wavs, out_dir)
        Path(args.result_json).write_text(
            json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return

    # Coordinator mode
    wav_files = sorted(AUDIO_DIR.glob("*.wav"))
    if not wav_files:
        print(f"No .wav files found in {AUDIO_DIR}. Run generate_dummy_stt_audio.py first.")
        sys.exit(1)

    print(f"Found {len(wav_files)} audio files in {AUDIO_DIR}: {[w.name for w in wav_files]}")

    env_cfg = parse_env_file(AI_SERVICE_ENV)
    unload_ollama(env_cfg)

    ground_truths: Dict[str, str] = {}
    for w in wav_files:
        gt_txt = w.with_suffix(".txt")
        if gt_txt.exists():
            ground_truths[w.stem] = gt_txt.read_text(encoding="utf-8").strip()

    all_runs: List[Dict[str, Any]] = []
    for eng in ENGINES:
        run_data = run_engine_subprocess(eng, wav_files)
        # Compute WER/CER
        for f in run_data["files"]:
            gt = ground_truths.get(f["stem"])
            if gt:
                wer, cer = compute_wer_cer(gt, f["text"])
                f["wer"] = round(wer, 4)
                f["cer"] = round(cer, 4)
            else:
                f["wer"] = None
                f["cer"] = None
        all_runs.append(run_data)

    # Optional RSI normalization check
    rsi_online = check_rsi_service()
    if rsi_online:
        print("\n=== Running optional RSI normalization check (http://127.0.0.1:8002) ===")
        for run in all_runs:
            for f in run["files"]:
                vtt_content = Path(f["vtt_path"]).read_text(encoding="utf-8")
                f["rsi"] = run_rsi_normalize_vtt(vtt_content)
    else:
        print("\n[RSI] rsi-service offline; skipping optional normalization check.")

    report_md = generate_report(all_runs, ground_truths, rsi_online)
    REPORT_PATH.write_text(report_md, encoding="utf-8")
    print(f"\n[DONE] Report written to: {REPORT_PATH}")
    print(f"[DONE] VTT outputs saved under: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
