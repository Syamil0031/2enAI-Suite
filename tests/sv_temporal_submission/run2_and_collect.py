import json
import time
from pathlib import Path
import requests

out_dir = Path("tests/sv_temporal_submission")
out_dir.mkdir(parents=True, exist_ok=True)
wav = Path("tests/stt_real_audio/sudirman_16k.wav")

t0 = time.perf_counter()
with wav.open("rb") as f:
    r = requests.post(
        "http://127.0.0.1:8081/jobs",
        files={"file": ("sudirman_scicom_transducer.wav", f, "audio/wav")},
        timeout=30,
    )
print("POST /jobs:", r.status_code, r.text, flush=True)
r.raise_for_status()
job = r.json()
job_id = job.get("jobId") or job.get("id")

while True:
    st = requests.get(f"http://127.0.0.1:8081/jobs/{job_id}", timeout=10).json()
    status = str(st.get("status", "")).upper()
    elapsed = time.perf_counter() - t0
    print(f"[{elapsed:5.1f}s] status={status}", flush=True)
    if status in ("COMPLETED", "SUCCEEDED", "DONE", "FAILED", "ERROR"):
        break
    if elapsed > 300:
        raise TimeoutError("Run 2 timed out")
    time.sleep(3)

print("FINAL:", json.dumps(st, indent=2), flush=True)
(out_dir / "run2_meta.json").write_text(
    json.dumps({"elapsed_s": round(time.perf_counter() - t0, 2), "job": st}, indent=2),
    encoding="utf-8",
)


def fmt_ts(sec: float) -> str:
    ms = max(0, int(round(float(sec) * 1000)))
    h, r = divmod(ms, 3600000)
    m, r = divmod(r, 60000)
    s, ms = divmod(r, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def fetch_and_save_vtt(meta_path: Path, vtt_path: Path) -> None:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    key = meta["job"]["transcriptObjectKey"]
    url = f"http://127.0.0.1:8088/remote.php/dav/files/admin/asr-poc/{key}"
    resp = requests.get(url, auth=("admin", "AdminNextcloud123!"), timeout=15)
    resp.raise_for_status()
    data = resp.json()
    segs = data.get("segments", data) if isinstance(data, dict) else data
    lines = ["WEBVTT", ""]
    idx = 1
    for seg in segs:
        txt = " ".join(str(seg.get("text", "")).strip().split())
        if not txt:
            continue
        spk = seg.get("speaker") or "Speaker_1"
        start_s = seg["start"]
        end_s = seg["end"]
        lines.append(str(idx))
        lines.append(f"{fmt_ts(start_s)} --> {fmt_ts(end_s)}")
        lines.append(f"{spk}: {txt}")
        lines.append("")
        idx += 1
    vtt_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[SAVED] {vtt_path} ({idx - 1} cues)", flush=True)


fetch_and_save_vtt(out_dir / "run1_meta.json", out_dir / "01_faster_whisper.vtt")
fetch_and_save_vtt(out_dir / "run2_meta.json", out_dir / "02_scicom_transducer.vtt")
