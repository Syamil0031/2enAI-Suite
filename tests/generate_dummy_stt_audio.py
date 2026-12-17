"""
Generate dummy Malaysian audio dataset (16kHz mono WAV) with exact ground-truth
.txt and .vtt transcripts using edge-tts (ms-MY-OsmanNeural & ms-MY-YasminNeural)
and ffmpeg.

Outputs to: tests/stt_dummy_audio/
  - formal_malay_01.{wav,txt,vtt}
  - manglish_01.{wav,txt,vtt}
  - loghat_01.{wav,txt,vtt}
"""

import asyncio
import os
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import List, Tuple

import edge_tts

OUTPUT_DIR = Path(__file__).resolve().parent / "stt_dummy_audio"
SILENCE_GAP_SEC = 0.45

VOICE_OSMAN = "ms-MY-OsmanNeural"
VOICE_YASMIN = "ms-MY-YasminNeural"

# Each entry: (voice, text)
SCENARIOS: dict[str, List[Tuple[str, str]]] = {
    "formal_malay_01": [
        (
            VOICE_OSMAN,
            "Selamat pagi semua. Terima kasih kerana menghadiri mesyuarat penyelarasan projek suku kedua tahun 2026.",
        ),
        (
            VOICE_YASMIN,
            "Selamat pagi tuan. Berdasarkan laporan terkini, perbelanjaan operasi bagi bulan Mei adalah sebanyak RM 45,200, iaitu 8 peratus di bawah bajet asal.",
        ),
        (
            VOICE_OSMAN,
            "Baik, prestasi kewangan amat memuaskan. Bagaimana pula dengan jadual pelaksanaan sistem pengurusan dokumen digital?",
        ),
        (
            VOICE_YASMIN,
            "Ujian penerimaan pengguna akan bermula pada 15 Jun 2026 dan dijangka selesai sepenuhnya menjelang 30 Jun.",
        ),
        (
            VOICE_OSMAN,
            "Sila pastikan semua ketua bahagian menghantar minit mesyuarat serta pelan tindakan masing-masing sebelum pukul lima petang hari Khamis ini.",
        ),
        (
            VOICE_YASMIN,
            "Faham tuan. Saya akan mengedarkan senarai tindakan melalui e-mel rasmi jabatan sejurus selepas mesyuarat ini tamat.",
        ),
    ],
    "manglish_01": [
        (
            VOICE_OSMAN,
            "Eh guys, kita kena deploy API ni before Jumaat, nanti client bising pulak sebab demo dia minggu depan.",
        ),
        (
            VOICE_YASMIN,
            "Alamak, backend punya endpoint dah ready, tapi database migration kat staging server masih ada error sikit.",
        ),
        (
            VOICE_OSMAN,
            "Takpe, nanti lepas lunch kita pair programming sekejap. Jangan lupa check Docker container dengan Redis cache sekali.",
        ),
        (
            VOICE_YASMIN,
            "Okay cun. Lagi satu, QA team cakap login page punya latency agak slow bila ramai user hit serentak.",
        ),
        (
            VOICE_OSMAN,
            "Hmm, maybe kita kena tambah index kat table users tu. Kau push je hotfix ke branch staging dulu, nanti aku review pull request.",
        ),
        (
            VOICE_YASMIN,
            "Alright boss, nanti dah settle semua test cases aku update dalam grup WhatsApp dengan Jira board sekali.",
        ),
    ],
    "loghat_01": [
        (
            VOICE_OSMAN,
            "Hang pi mana tadi? Aku dok cari hang merata dah, takdan nak habaq pasai mesyuarat petang ni.",
        ),
        (
            VOICE_YASMIN,
            "Eh sorry lah, kawe gi kedai kopi depan tu kejap beli ayor. Demo royak mesyuarat mula pukul tiga kan?",
        ),
        (
            VOICE_OSMAN,
            "Haah, pukul tiga tepat. Tapi bos habaq kalau hang takdan siap laporan tu, hantar draf dulu pun takpa.",
        ),
        (
            VOICE_YASMIN,
            "Beres, kawe dah siap separuh dah. Nanti demo tolong tengokkan sikit bahagian bajet, takut ada salah kira.",
        ),
        (
            VOICE_OSMAN,
            "Boleh ja, takdak hal. Satgi kita dok sembang kat bilik mesyuarat sambil minum ayor kopi panas.",
        ),
        (
            VOICE_YASMIN,
            "Molek sangat tu. Kawe kemas fail atas meja ni dulu, lepas tu terus naik tingkat dua.",
        ),
    ],
}


def format_vtt_timestamp(seconds: float) -> str:
    ms_total = int(round(seconds * 1000))
    hours = ms_total // 3_600_000
    rem = ms_total % 3_600_000
    minutes = rem // 60_000
    rem %= 60_000
    secs = rem // 1000
    ms = rem % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"


def get_wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return frames / float(rate)


def run_ffmpeg(args: List[str]) -> None:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + args
    subprocess.run(cmd, check=True)


async def synth_turn_mp3(voice: str, text: str, out_mp3: Path) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice)
    await communicate.save(str(out_mp3))


async def generate_scenario(name: str, turns: List[Tuple[str, str]]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    wav_out = OUTPUT_DIR / f"{name}.wav"
    txt_out = OUTPUT_DIR / f"{name}.txt"
    vtt_out = OUTPUT_DIR / f"{name}.vtt"

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        silence_wav = tmp / "silence.wav"
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=16000:cl=mono",
                "-t",
                f"{SILENCE_GAP_SEC:.3f}",
                "-c:a",
                "pcm_s16le",
                str(silence_wav),
            ]
        )

        concat_entries: List[Path] = []
        vtt_cues: List[Tuple[float, float, str]] = []
        current_time = 0.0

        for idx, (voice, text) in enumerate(turns):
            mp3_path = tmp / f"turn_{idx:02d}.mp3"
            wav_path = tmp / f"turn_{idx:02d}.wav"
            await synth_turn_mp3(voice, text, mp3_path)
            run_ffmpeg(
                [
                    "-i",
                    str(mp3_path),
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-c:a",
                    "pcm_s16le",
                    str(wav_path),
                ]
            )
            dur = get_wav_duration(wav_path)
            start_t = current_time
            end_t = current_time + dur
            vtt_cues.append((start_t, end_t, text))
            concat_entries.append(wav_path)
            current_time = end_t

            if idx < len(turns) - 1:
                concat_entries.append(silence_wav)
                current_time += SILENCE_GAP_SEC

        # Concatenate all wavs into final 16kHz mono WAV
        concat_list = tmp / "concat.txt"
        with concat_list.open("w", encoding="utf-8") as f:
            for p in concat_entries:
                posix_p = p.as_posix().replace("'", "'\\''")
                f.write(f"file '{posix_p}'\n")

        run_ffmpeg(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-ar",
                "16000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(wav_out),
            ]
        )

    total_dur = get_wav_duration(wav_out)
    full_text = " ".join(text for _, text in turns)
    txt_out.write_text(full_text + "\n", encoding="utf-8")

    vtt_lines = ["WEBVTT", ""]
    for i, (s, e, text) in enumerate(vtt_cues, start=1):
        vtt_lines.append(str(i))
        vtt_lines.append(f"{format_vtt_timestamp(s)} --> {format_vtt_timestamp(e)}")
        vtt_lines.append(text)
        vtt_lines.append("")
    vtt_out.write_text("\n".join(vtt_lines), encoding="utf-8")

    print(
        f"[OK] {name}: {total_dur:.2f}s | {len(turns)} turns -> {wav_out.name}, {txt_out.name}, {vtt_out.name}"
    )


async def main() -> None:
    print(f"Generating dummy Malaysian STT dataset in: {OUTPUT_DIR}")
    for name, turns in SCENARIOS.items():
        await generate_scenario(name, turns)
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
