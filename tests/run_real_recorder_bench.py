"""Run all 3 STT engines on tests/stt_real_audio/recorder_16k.wav."""

import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_stt_models as bm

WAV = Path(__file__).resolve().parent / "stt_real_audio" / "recorder_16k.wav"
OUT_ROOT = Path(__file__).resolve().parent / "stt_benchmark_outputs" / "real_recorder"
CACHE_DIR = Path(__file__).resolve().parent / ".cache_stt_bench"
BENCH_SCRIPT = Path(__file__).resolve().parent / "benchmark_stt_models.py"


def main() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    env_cfg = bm.parse_env_file(bm.AI_SERVICE_ENV)
    bm.unload_ollama(env_cfg)

    order = ["scicom_transducer", "scicom_ctc", "faster_whisper"]
    eng_map = {e["id"]: e for e in bm.ENGINES}
    runs = []

    for eid in order:
        eng = eng_map[eid]
        out_dir = OUT_ROOT / eid
        out_dir.mkdir(parents=True, exist_ok=True)
        res_json = CACHE_DIR / f"real_recorder_{eid}.json"
        if res_json.exists():
            res_json.unlink()

        peak_vram = [bm.get_gpu_vram_used_mb()]
        stop_evt = threading.Event()

        def poll() -> None:
            while not stop_evt.is_set():
                v = bm.get_gpu_vram_used_mb()
                if v > peak_vram[0]:
                    peak_vram[0] = v
                time.sleep(0.5)

        t = threading.Thread(target=poll, daemon=True)
        t.start()

        print(f"\n=== Running {eng['label']} on Recorder.m4a ===", flush=True)
        proc = subprocess.run(
            [
                eng["python"],
                str(BENCH_SCRIPT),
                "--worker",
                eid,
                "--out-dir",
                str(out_dir),
                "--result-json",
                str(res_json),
                str(WAV),
            ]
        )
        stop_evt.set()
        t.join(timeout=2)
        if proc.returncode != 0 or not res_json.exists():
            raise RuntimeError(f"Worker {eid} failed (rc={proc.returncode})")

        data = json.loads(res_json.read_text(encoding="utf-8"))
        data["peak_vram_mb"] = round(
            max(float(data.get("peak_vram_mb", 0.0)), peak_vram[0]), 1
        )
        src_vtt = out_dir / "recorder_16k.vtt"
        dst_vtt = out_dir / "Recorder.vtt"
        if src_vtt.exists():
            shutil.move(str(src_vtt), str(dst_vtt))
        data["files"][0]["vtt_path"] = str(dst_vtt)
        f0 = data["files"][0]
        print(
            f"[OK] {eid}: latency={f0['latency_s']}s, rtf={f0['rtf']}, cues={f0['num_cues']}, "
            f"peak_vram={data['peak_vram_mb']}MB, peak_ram={data['peak_ram_mb']}MB",
            flush=True,
        )
        runs.append(data)

    rsi_online = bm.check_rsi_service()
    if rsi_online:
        print("\n=== Running RSI normalize check ===", flush=True)
        for r in runs:
            vtt_txt = Path(r["files"][0]["vtt_path"]).read_text(encoding="utf-8")
            r["files"][0]["rsi"] = bm.run_rsi_normalize_vtt(vtt_txt)
            rsi_info = r["files"][0]["rsi"]
            cnt = (rsi_info or {}).get("applied_count", "ERR")
            print(f"[RSI] {r['engine']}: applied_rules={cnt}", flush=True)

    summary_path = CACHE_DIR / "real_recorder_summary.json"
    summary_path.write_text(
        json.dumps({"rsi_online": rsi_online, "runs": runs}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n[DONE] Saved summary -> {summary_path}", flush=True)


if __name__ == "__main__":
    main()
