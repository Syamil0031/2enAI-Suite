# PLAUD NOTE Clone — `rust-anything` Edition (Hybrid Python + Rust PyO3)

> [!IMPORTANT]
> Ini ialah **salinan projek versi [`rust-anything`](https://github.com/erkamyaman/rust-anything)** daripada projek asal `AI Minute Meeting pdf` (projek asal tidak disentuh).
> Modul deterministik teras (**6 modul, 51 fungsi**) dalam `ai-service/` telah diport ke Rust (`#![forbid(unsafe_code)]`) melalui jambatan PyO3, dibuktikan **15,259 / 15,259 kes sepadan (100%, 0% fallback)** dengan `rust-anything diff` & `rust-anything gate` (12/12 lulus pada kesemua 6 crate), dan disahkan dengan **48 / 48 ujian automatik** (`RUST_ANYTHING_MODE=new` & `old`).
>
> **Kawalan pantas (`rust-anything-env.ps1`):**
> ```powershell
> . .\rust-anything-env.ps1
> rust-anything diff   .\ai-service\rust\minutes-core-rs
> rust-anything bench  .\ai-service\rust\minutes-core-rs
> rust-anything gate   .\ai-service\rust\minutes-core-rs
> rust-anything disable .\ai-service\rust\minutes-core-rs   # kembali ke Python 100%
> rust-anything enable  .\ai-service\rust\minutes-core-rs   # aktifkan semula Rust
> ```
> Pelan gelombang migrasi & ADR: [ai-service/rust/MAP.md](ai-service/rust/MAP.md) · [ai-service/rust/DECISIONS.md](ai-service/rust/DECISIONS.md) · [ai-service/rust/GLOSSARY.md](ai-service/rust/GLOSSARY.md)

---

Sistem klon PLAUD NOTE **100% *self-hosted* dan *offline-first*** untuk pemprosesan rakaman audio/video serta transkrip mesyuarat (Bahasa Melayu & Bahasa Inggeris), analisis kandungan berasaskan AI tempatan (**Ollama `qwen3:4b-instruct-2507-q4_K_M`**), lapisan pascapemprosesan deterministik anti-halusinasi, dan penjanaan minit mesyuarat rasmi piawaian **SV / JPA / MAMPU Malaysia** dalam dwi-format **PDF Rasmi** dan **Microsoft Word (`.docx`)**.

---

## 🎯 Gambaran Keseluruhan Sistem & Kes Penggunaan (5W1H)

| Dimensi | Penerangan |
| :--- | :--- |
| **What (Apa)** | Pembantu Minit Mesyuarat AI tempatan yang menukar rakaman audio/video atau transkrip `.vtt` menjadi minit mesyuarat rasmi Bahasa Melayu piawaian DBP/SV dalam format **PDF** dan **DOCX** dengan tindakan susulan berstruktur **5W1H**. |
| **Who (Siapa)** | Urus setia mesyuarat, pengurus projek, pegawai sektor awam, dan pasukan korporat yang memerlukan draf minit tepat tanpa mendedahkan data sulit kepada awan pihak ketiga. |
| **Why (Mengapa)** | Menghapuskan halusinasi LLM (angka rekaan, tarikh akhir palsu, tugasan lampau) sambil mengekalkan **100% privasi luar talian** pada perkakasan GPU 4GB VRAM yang jimat kos. |
| **Where (Di Mana)** | Berjalan sepenuhnya pada mesin tempatan (`127.0.0.1` / `localhost` / `::1`) — FastAPI (`:8000`), Ollama (`:11434`), LibreChat UI, dan UniServerZ PHP/MySQL. |
| **When (Bila)** | Dijalankan atas permintaan sebaik sahaja fail `.vtt` atau rakaman audio/video dimuat naik; model ASR dan LLM bertukar milik VRAM secara dinamik mengikut fasa kerja. |
| **How (Bagaimana)** | Pengindeksan baris `[L001]` -> 3 panggilan Ollama berjujukan (*KV-cache optimized*) -> pengesahan deterministik `grounding.py` (petikan verbatim, angka, tarikh akhir, 5W1H) -> `normalize_sv_minutes_pipeline` -> eksport PDF & DOCX. |

---

## 🔄 1. Aliran Pipeline End-to-End (Gambaran Keseluruhan)

Sistem memproses input audio, video, atau transkrip sehingga menghasilkan dokumen minit mesyuarat rasmi melalui **8 fasa automatik**:

```mermaid
flowchart TD
    A["1. Input Fail Mesyuarat<br/>• Audio/Video: .mp3, .wav, .m4a, .mp4, .ogg, .webm<br/>• Transkrip: .vtt (WebVTT), .json, .txt<br/>• Resolusi Fail Selamat & Semakan Path Traversal"] --> B{"Jenis Input?"}

    B -- "Audio / Video" --> C["2A. Transkripsi Tempatan (faster-whisper)<br/>• Lazy-load + Ollama keep_alive:0 handoff<br/>• Penapis VAD & auto-kesan BM/BI + Timestamp<br/>• Auto-unload CUDA cache (finally:) sebelum LLM"]
    B -- "Transkrip (.vtt / .json / .txt)" --> D["2B. Parser & Indeks Baris Deterministik<br/>• Sifar beban GPU PyTorch/ASR untuk fail .vtt<br/>• Indeks setiap giliran: [L001], [L002], ...<br/>• Ekstrak penutur & segmentasi topik kronologi"]

    C --> E["3. Quality Gate Transkrip<br/>• Semak panjang minimum (&ge;15 perkataan)<br/>• Kesan gelung pengulangan/halusinasi Whisper (&le;40%)"]
    D --> E

    E --> F["4. 3 Panggilan Ollama Berjujukan (KV-Cache Optimized)<br/>• Prefix sistem & transkrip [L001] sama pada semua panggilan<br/>• Panggilan 1: Tajuk, Metadata, Seksyen 1, 2 & Penutup<br/>• Panggilan 2: Seksyen 3 (keputusan + line_id + quote)<br/>• Panggilan 3: Seksyen 4 (5W1H + line_id + quote — langkau jika sesi tanpa tindakan)"]

    F --> G["5. Pengesahan Deterministik (grounding.py)<br/>• Sahkan line_id & petikan verbatim (&ge;0.85 fallback)<br/>• Tolak angka halusinasi, kerja lampau & soalan terjawab<br/>• Sahkan 5W1H (where/how/why) & tarikh akhir"]

    G --> H["6. Pascapemprosesan DBP/SV (normalize_sv_minutes_pipeline)<br/>• Buang awalan prompt bocor & fokus generik<br/>• Gabung ayat 5W1H ke jadual 4 lajur + nota Semakan 5W1H"]

    H --> I["7. Penjanaan Dokumen Dwi-Format (Thread-Safe)<br/>• ReportLab (pdf_generator.py) &rarr; PDF Rasmi<br/>• python-docx (docx_generator.py) &rarr; Word (.docx) Boleh Diedit"]

    I --> J["8. Hasil & Edaran<br/>• Ringkasan Markdown dalam LibreChat / UI<br/>• Pautan Muat Turun PDF & Word (.docx)"]
```

---

## 🧠 2. Aliran Terperinci Pipeline Pascapemprosesan (`normalize_sv_minutes_pipeline`)

Bagi memastikan output model 3B setempat sentiasa tepat, bebas halusinasi, dan mematuhi format korporat Malaysia tanpa *hardcoding* domain, setiap JSON output LLM melalui **7 lapisan pengesahan deterministik**:

```mermaid
flowchart LR
    IN["JSON Mentah LLM<br/>+ Transkrip Asal"] --> S1["1. Tajuk & Grounding<br/>• Buang duplikasi kata<br/>  (elak MESYUARAT MESYUARAT)<br/>• Fallback tujuan pembukaan<br/>  jika tajuk terlalu pendek"]

    S1 --> S2["2. Metadata & Seksyen 1<br/>• Sekat tahun/zon masa/platform palsu<br/>• Kehadiran tepat daripada penutur<br/>• Ucapan Pengerusi wacana ketiga"]

    S2 --> S3["3. Seksyen 2 (Perkara Dibincangkan)<br/>• Segmentasi topik ikut kronologi<br/>• Tajuk neutral tanpa bias arah<br/>• Quality Gate gantikan stub kosong<br/>• Pembersihan ganti nama (tiada 'Pihaknya' tergantung)"]

    S3 --> S4["4. Seksyen 3 (Keputusan & Dasar)<br/>• Kekalkan status menunggu kelulusan<br/>• Kecualikan 'bersetuju' pihak luar<br/>• Tangkap larangan dasar & 'Setuju.'<br/>• Betulkan penyongsangan perbandingan angka"]

    S4 --> S5["5. Seksyen 4 (Tindakan Susulan)<br/>• Pisah sempadan ayat (buang soalan peralihan)<br/>• Lindungi ayat pasif 'akan di...'<br/>• Validasi tugasan (&ge;4 perkataan)<br/>• Override pemilik tugasan & gabung delegasi+pengesahan<br/>• Grounding tarikh akhir relatif (minggu depan, lusa, dll.)"]

    S5 --> S6["6. Seksyen 5 & Global Sweep<br/>• Penutup rasmi berasaskan transkrip<br/>• Sapuan global &lt;PLACEHOLDER&gt;<br/>• Semakan akhir setiap medan"]

    S6 --> OUT["SVMeetingMinutes<br/>Sedia untuk PDF & DOCX"]
```

---

## 🏗️ 3. Seni Bina Sistem (System Architecture)

```mermaid
graph TD
    User["Pengguna / Urus Setia"] -->|Web / Chat UI| ClientUI["LibreChat Agent UI / PWA Frontend"]
    ClientUI -->|REST API / OpenAPI Tool| FastAPI["FastAPI AI Microservice (:8000)"]

    subgraph AI_Engine ["ai-service/ (Python 3.10+)"]
        FastAPI -->|Speech-to-Text| Whisper["faster-whisper (CUDA GPU / CPU int8)"]
        FastAPI -->|Structured Extraction| Ollama["Ollama Local LLM (qwen3:4b-instruct-2507-q4_K_M)"]
        FastAPI -->|Post-Processing| Pipeline["normalize_sv_minutes_pipeline()"]
        Pipeline -->|PDF Export| ReportLab["ReportLab (Thread-Safe NumberedCanvas)"]
        Pipeline -->|DOCX Export| DocxEngine["python-docx Engine"]
    end

    subgraph Storage_Stack ["backend/ & LibreChat Storage"]
        FastAPI -.->|Resolusi Fail Terkini| Uploads["LibreChat Uploads (Depth-4 + Attachment Boost)"]
        ClientUI -.->|Rekod & Arkib| PHPBackend["PHP REST API (UniServerZ / MySQL)"]
    end

    ReportLab -->|Muat Turun PDF| ClientUI
    DocxEngine -->|Muat Turun .docx| ClientUI
```

### Komponen Utama
1. **AI Microservice (`ai-service/`):** Dibina dengan **FastAPI**, **faster-whisper**, **Ollama (`qwen3:4b-instruct-2507-q4_K_M`)**, **ReportLab**, dan **python-docx**. Menguruskan transkripsi *non-blocking*, ekstraksi JSON berstruktur, pascapemprosesan deterministik, serta penjanaan PDF & Word.
2. **Integrasi LibreChat Agent:** Dikonfigurasikan sebagai *OpenAPI Action Tool* (`http://localhost:8000/openapi.json`) dengan sokongan pengesanan fail terkini secara pintar (mengambil kira masa lampiran mesej LibreChat & imbasan subdirektori).
3. **Backend PHP & PWA (`backend/`):** API PHP di atas UniServerZ (Apache/MySQL) untuk penyimpanan rekod mesyuarat, status tindakan susulan, dan arkib tempatan.

---

## 🌟 4. Ciri-Ciri Utama & Jaminan Kualiti

1. **100% Privasi & Luar Talian (*Offline-First*):** Tiada audio, transkrip, atau dokumen mesyuarat dihantar ke pelayan awan pihak ketiga. Sesuai untuk mesyuarat pengurusan, kewangan, perundangan, dan sektor awam.
2. **100% *Topic-Agnostic* (Sifar *Overfitting*):** Semua peraturan pascapemprosesan berasaskan struktur tatabahasa Melayu/Inggeris dan format minit rasmi — tiada kata kunci domain, nama individu, atau angka syarikat yang di-*hardcode*.
3. **Kawalan Anti-Halusinasi Menyeluruh:**
   * **Tajuk & Metadata:** Mengelakkan duplikasi awalan tajuk (`MESYUARAT MESYUARAT`), menyekat tarikh/tahun/zon masa (`WIB`, dll.) serta platform maya palsu (`Zoom`/`Google Meet`/`WebVTT`), dan menjana tajuk deskriptif daripada pembukaan mesyuarat apabila tajuk LLM terlalu pendek.
   * **Perkara Dibincangkan (Seksyen 2):** Segmentasi topik mengikut kronologi sebenar, pembetulan tajuk neutral, penghapusan pengulangan tajuk (*heading echo*), penyekatan kebocoran tugasan/penutup, dan penukaran gaya bahasa rasmi pihak ketiga tanpa ganti nama tergantung (`Pihaknya`).
   * **Keputusan Mesyuarat (Seksyen 3):** Mengekalkan perbezaan antara perkara *menunggu kelulusan* berbanding *diluluskan*, mengecualikan ayat status pihak luar (`akaun/pelanggan yang bersetuju`), menangkap ketetapan larangan dasar (`supaya tidak ... tanpa kelulusan`, `tidak dibenarkan ... tanpa kelulusan`, `had maksimum ... tanpa kelulusan`) serta pengesahan pengerusi (`Setuju.`), dan membetulkan penyongsangan perbandingan angka (`ke bawah` vs `melebihi`).
   * **Tindakan Susulan (Seksyen 4):** Pemisahan sempadan ayat (menyekat soalan peralihan topik daripada bocor ke sel tugasan), perlindungan ayat pasif (`akan dikongsikan`/`akan dihantar` tidak dipotong menjadi satu perkataan), validator tugasan minimum 4 perkataan, penetapan pemilik tugasan sebenar (*named-assignee delegation override*), penggabungan delegasi + pengesahan yang mengutamakan frasa aktif lengkap dengan tarikh sasaran paling spesifik, serta penangkapan tarikh akhir relatif (`minggu depan`, `minggu hadapan`, `bulan depan`, `esok`, `lusa`, `hujung minggu ini`, `akhir bulan`).
4. **Dwi-Eksport Piawaian SV / JPA / MAMPU:**
   * **PDF Rasmi (`ReportLab`):** *Thread-safe* (`make_numbered_canvas`), header/footer muka surat dinamik, penomboran hierarki (`1.1`, `2.1.1`, `3.1`), jadual tindakan susulan 4 lajur, serta `keepWithNext`/`KeepTogether`.
   * **Word (`.docx`) (`python-docx`):** Boleh disunting terus oleh urus setia sebelum edaran rasmi.

### Pengoptimuman GPU 4GB VRAM (RTX 3050 + `qwen3:4b`)
* **Sifar Pramuatan GPU Semasa Melahu:** Kedua-dua `ai-service/main.py` dan `services/asr-tools/python/persistent_worker.py` menggunakan *strict lazy-loading* untuk model Whisper (`turbo` / `small`). Muat naik fail `.vtt` menggunakan **0 MiB VRAM** PyTorch/ASR.
* **Serah Terima VRAM Ketat (ASR ↔ Ollama):**
  1. Sebelum Whisper dimuatkan pada CUDA untuk fail audio, sistem menghantar permintaan nyahmuat Ollama (`POST /api/generate` dengan `"keep_alive": 0`).
  2. Sebaik sahaja transkripsi selesai (dalam blok `finally:`), model Whisper dinyahmuat serta-merta (`del model`, `gc.collect()`, `torch.cuda.empty_cache()`) supaya keseluruhan ~4GB VRAM bebas sebelum `generate_meeting_minutes_via_ollama()`.
* **Tetapan Persekitaran Disyorkan (4GB VRAM):**
  ```powershell
  # Wajib untuk RTX 3050 4GB supaya qwen3:4b-instruct-2507-q4_K_M berjalan pada 100% GPU (bukan CPU)
  $env:OLLAMA_NUM_PARALLEL = "1"
  $env:OLLAMA_CONTEXT_LENGTH = "4096"
  $env:OLLAMA_FLASH_ATTENTION = "1"
  $env:OLLAMA_KV_CACHE_TYPE = "q4_0"
  ```
* **Kelajuan Sebenar (100% GPU pada RTX 3050):** ~**20s – 90s** setiap mesyuarat (peningkatan **8.6× – 11.0×** berbanding pelaksanaan CPU).

### Anti-Halusinasi, Tindakan 5W1H Ketat & Keselamatan Loopback
* **Grounding Petikan Berindeks (`ai-service/grounding.py`):** Setiap keputusan (Seksyen 3) dan tindakan susulan (Seksyen 4) wajib menyertakan `line_id` (`[L001]`, ...) dan `quote` verbatim. Item ditolak secara deterministik jika `line_id` tidak wujud, petikan tidak sepadan (fallback bertindih token `>= 0.85`), mengandungi angka halusinasi, merujuk kerja lampau yang sudah selesai (`sudah menukar`, `telah disiapkan`), atau soalan yang sudah dijawab.
* **Tindakan Susulan 5W1H:** Skema `SEC4_JSON_SCHEMA` mengekstrak medan teras (`who`, `what`, `when`) dan medan konteks pilihan (`where`, `how`, `why`) yang disahkan terhadap baris dipetik serta ±1 baris bersebelahan penutur sama — medan pilihan tidak berasas dikosongkan (`""`) tanpa menggugurkan tindakan sah, dan digabungkan menjadi satu ayat formal Bahasa Melayu dalam jadual 4 lajur sedia ada.
* **Peringatan Automatik `Semakan 5W1H`:** Jika mana-mana tindakan mempunyai `"Tidak dinyatakan"` bagi pemilik (`who`) atau tarikh sasaran (`when`), sistem menambah peringatan automatik di bahagian `PERKARA UNTUK PENGESAHAN SEBELUM EDARAN RASMI` menyenaraikan nombor `Bil.` berkaitan.
* **Penguatkuasaan Host Loopback-Sahaja:** `validate_ollama_host()` hanya membenarkan `OLLAMA_HOST` / `OLLAMA_BASE_URL` pada alamat *loopback* (`127.0.0.1`, `localhost`, `::1`) bagi menghalang kebocoran data mesyuarat secara tidak sengaja, melainkan diatasi secara eksplisit melalui `OLLAMA_ALLOW_NON_LOOPBACK=true`.

---

## 📁 5. Struktur Direktori

```text
AI Minute Meeting pdf/
├── ai-service/                        # Pelayan mikro AI (FastAPI, Whisper, Ollama, PDF & DOCX)
│   ├── main.py                        # API teras, skema JSON 5W1H, 3-panggilan Ollama & normalize_sv_minutes_pipeline()
│   ├── grounding.py                   # Indeks baris [L001], pengesahan petikan/angka/tarikh/5W1H & sekatan loopback
│   ├── minutes_core.py                # Utiliti deterministik teras (disokong jambatan Rust PyO3)
│   ├── canvas_a2ui.py                 # Pengurusan job & permukaan A2UI Canvas (VTT <-> JSON cues)
│   ├── static/a2ui-canvas.js          # Panel sisi interaktif A2UI Canvas untuk LibreChat (semak/edit/muat turun VTT)
│   ├── pdf_generator.py               # Penjana PDF rasmi piawaian SV (ReportLab, thread-safe)
│   ├── docx_generator.py              # Penjana dokumen Word (.docx) boleh disunting (python-docx)
│   ├── requirements.txt               # Senarai kebergantungan Python
│   ├── .env.example                   # Templat konfigurasi persekitaran
│   ├── start.bat / start_rust.bat     # Pelancar pantas AI Microservice
│   ├── generated_pdfs/                # Output fail PDF yang dijana
│   └── generated_docs/                # Output fail Word (.docx) yang dijana
├── backend/                           # Pelayan API PHP (UniServerZ / Apache / MySQL)
│   ├── api/                           # Endpoint REST API PHP (upload, meetings, meeting_detail, update_action_item, health)
│   ├── config/                        # Konfigurasi PDO MySQL & CORS
│   ├── services/                      # AIServiceClient, VttParser & JsonTranscriptParser
│   └── database/                      # Skrip skema pangkalan data MySQL
├── test_production_verification.py    # 62 ujian unit & integrasi produksi (grounding 5W1H, anti-halusinasi, keselamatan, API)
├── test_adversarial_domains.py        # 4 ujian domain tidak pernah dilihat (Akademik, Perundangan, Standup, DevOps Manglish)
├── Jalankan_PLAUD.bat / _RUST.bat     # Master Fast Launcher (AI Microservice + LibreChat)
└── README.md                          # Dokumentasi utama projek
```

---

## ⚡ 6. Permulaan Pantas (Quick Start)

### Keperluan Sistem
* **OS:** Windows 10 / 11 (64-bit)
* **Python:** 3.10+ (persekitaran maya tersedia di `ai-service/venv`)
* **Ollama:** Pastikan model `qwen3:4b-instruct-2507-q4_K_M` telah dipasang:
  ```bash
  ollama pull qwen3:4b-instruct-2507-q4_K_M
  ```
* **GPU (Disyorkan):** NVIDIA GPU 4GB+ VRAM (CUDA) untuk kelajuan penuh, atau CPU (`int8`).

### Menjalankan AI Microservice
1. Klik dua kali `ai-service/start.bat` (atau jalankan `Jalankan_PLAUD.bat` untuk pelancaran penuh bersama LibreChat).
2. Akses perkhidmatan di:
   * **API Base:** `http://localhost:8000`
   * **Swagger UI:** `http://localhost:8000/docs`
   * **OpenAPI Schema:** `http://localhost:8000/openapi.json`
   * **Health Check:** `http://localhost:8000/health`

---

## 🔌 7. Rujukan Endpoint REST API Utama

| Kaedah | Laluan Endpoint | Penerangan Ringkas |
| :--- | :--- | :--- |
| `POST` | `/api/v1/tools/process-meeting` | **Tool Utama LibreChat:** Memproses fail audio/video/transkrip, menjana minit berstruktur, serta mengeksport fail PDF & Word. |
| `GET` | `/api/v1/tools/list-meetings` | Menyenaraikan fail mesyuarat terkini yang dimuat naik mengikut susunan tarikh/lampiran terbaru. |
| `POST` | `/api/v1/tools/generate-pdf` | Menjana fail PDF terus daripada struktur data minit JSON. |
| `POST` | `/api/v1/tools/generate-docx` | Menjana fail Word (`.docx`) terus daripada struktur data minit JSON. |
| `GET` | `/api/v1/pdf/{filename}` | Memuat turun / pratonton fail PDF yang telah dijana. |
| `GET` | `/api/v1/docx/{filename}` | Memuat turun fail Word (`.docx`) yang telah dijana. |
| `GET` | `/api/v1/vtt/{filename}` | Memuat turun fail WebVTT (`.vtt`) yang telah dijana/disunting. |
| `GET` | `/api/v1/canvas/{job_id}/surface` | Memuatkan permukaan A2UI Canvas (audio, senarai segmen VTT, dan metadata job). |
| `POST` | `/api/v1/canvas/{job_id}/action` | Menyimpan suntingan VTT ke Nextcloud (`save_vtt_nextcloud`) atau tindakan Canvas lain. |
| `POST` | `/api/v1/process-audio` | Muat naik terus (*multipart/form-data*) audio untuk transkripsi & ringkasan. |
| `POST` | `/api/v1/summarize-text` | Menjana minit berstruktur terus daripada teks transkrip sedia ada. |
| `GET` | `/health` | Semakan status kesihatan Whisper, Ollama, dan penjana dokumen. |

---

## 📑 8. Struktur Dokumen Minit Piawaian SV (JPA / MAMPU)

* **Kepala Surat & Running Header:** `<TAJUK MESYUARAT> | DRAF MINIT`
* **Jadual Metadata:** Tarikh / Masa, Tempat / Platform, Pengerusi / Kehadiran, Fokus Mesyuarat
* **Asas Penyediaan:** Nota semakan ketepatan berasaskan transkrip rakaman
* **1. Ucapan Pengerusi dan Tujuan Mesyuarat:** Penomboran `1.1`, `1.2` (wacana ketiga rasmi)
* **2. Perkara-Perkara Dibincangkan:** Topik kronologi `2.1`, `2.2` dengan perincian fakta `2.1.1`, `2.1.2`
* **3. Status Keputusan dan Perakuan Mesyuarat:** Ketetapan dasar, sasaran, dan persetujuan `3.1`, `3.2`
* **4. Tindakan Susulan:** Jadual rasmi 4 lajur (`Bil.`, `Tindakan / Perkara`, `Pihak berkaitan*`, `Sasaran / Status`)
* **5. Penutup & Catatan Pengesahan Sebelum Edaran**
* **Running Footer:** `Draf berdasarkan transkrip • Muka surat X`

---

## ✅ 9. Pengujian & Pengesahan Kualiti (Automated Verification)

Projek ini dilengkapi suite ujian automatik merangkumi **69 ujian unit, integrasi & adversarial (69/69 lulus)** (`test_production_verification.py` = 65 ujian + `test_adversarial_domains.py` = 4 ujian):

```powershell
# Semakan sintaks Python
.\ai-service\venv\Scripts\python.exe -m py_compile ai-service/main.py ai-service/grounding.py ai-service/minutes_core.py ai-service/pdf_generator.py ai-service/docx_generator.py

# Jalankan keseluruhan 69 ujian automatik
.\ai-service\venv\Scripts\python.exe test_production_verification.py
.\ai-service\venv\Scripts\python.exe test_adversarial_domains.py
```

### Skop Ujian Yang Disahkan (69/69 Lulus)
* **Grounding Petikan & 5W1H (Inspirasi Tacet):** Ujian suntikan halusinasi mengesahkan penolakan 100% keputusan rekaan, tindakan palsu yang memetik `line_id` sebenar, angka halusinasi (cth. `2GB`), tarikh akhir palsu, kerja lampau (`sudah menukar`), soalan terjawab, serta pelucutan medan pilihan 5W1H (`where`/`how`/`why`) yang tidak berasas dan penjanaan nota `Semakan 5W1H`.
* **Keselamatan Host & 4GB VRAM:** Ujian penguatkuasaan `OLLAMA_HOST` loopback-sahaja, had `num_ctx` selamat 4GB VRAM, dan *lazy-loading* Whisper tanpa membebankan GPU untuk fail `.vtt`.
* **Sifar *Benchmark Overfitting*:** Imbasan kod sumber memastikan tiada kata kunci/nama khusus domain di-*hardcode* serta ujian adversarial merentas 4 domain baharu (Akademik, Perundangan, Standup Harian, DevOps Manglish).
* **Grounding & Anti-Halusinasi:** Penyekatan tarikh/zon masa/platform/peserta palsu, sapuan global `<PLACEHOLDER>`, pembetulan penyongsangan perbandingan angka (`ke bawah` vs `melebihi`), dan pemeliharaan status *menunggu kelulusan*.
* **Ketepatan Tajuk, Seksyen 2, 3 & 4:** Pencegahan tajuk berulang (`MESYUARAT MESYUARAT`) + *fallback* tujuan pembukaan, segmentasi topik kronologi, pengecualian `"bersetuju"` pihak luar, penangkapan larangan dasar + `"Setuju."`, penghapusan `"Pihaknya"` tergantung, pemisahan ayat berbilang + tarikh akhir relatif (`minggu depan`, `lusa`, `akhir bulan`), serta perlindungan ayat pasif (`akan dikongsikan`) + keutamaan penggabungan delegasi aktif.
* **Keselamatan & Konkurensi:** Sekatan *path traversal* (HTTP 403), pengasingan `NumberedCanvas` ReportLab (*thread-safe*), pembaikan JSON terpotong, transkripsi Whisper *non-blocking*, dan kontrak penuh endpoint FastAPI.

---

## 📝 10. Rekod Kemas Kini Terkini (v2.3)

### v2.3 — A2UI Interactive Canvas (VTT-Only Review & Timestamp Editor)
* **Pemain Audio Dipin (`Audio Rakaman Asal`):** Pemain `<audio>` gelap dan padat dipin terus di bawah header tetap (`flex-shrink: 0`) supaya kekal kelihatan semasa menatal senarai segmen VTT.
* **Kawalan Main Balik Berasingan (Mula & Tamat):**
  * **Butang Mula (`▶ HH:MM:SS.ss`):** Main balik berterusan dari `cue.start`.
  * **Butang Tamat (`HH:MM:SS.ss ⏹`):** Main 1.5 saat terakhir (`Math.max(start, end - 1.5)`) dan berhenti automatik tepat di `cue.end` melalui satu pembolehubah `previewStopAt` (tiada *listener* bertindih).
* **Pelarasan Mikro `±0.5s` & Pratonton Automatik:** Butang `-` / `+` untuk kedua-dua masa mula dan tamat dengan kemas kini DOM setempat (*in-place*, tiada lompatan skrol), pembundaran 2 titik perpuluhan, serta had sempadan ketat (`0 <= start <= end - 0.1`, `end <= audio.duration`).
* **Editor Cap Masa Sebaris (`⋮`):** Menu 2 langkah sebaris (*inline*, sifar pop-up/modal) di bawah baris cap masa (`✎ Masa Mula`, `✎ Masa Tamat`) yang menerima format `HH:MM:SS.ss`, `MM:SS.ss`, atau saat mentah dengan sokongan kekunci `Enter` / `Escape`.
* **Mod VTT-Sahaja & Muat Turun Terus:** Bar tindakan bawah untuk Audio-to-VTT kini memaparkan **`Simpan ke Nextcloud`** (dengan status `"Menyimpan..."` dan kekal pada paparan VTT) serta **`Muat Turun VTT`** yang menjana fail `WEBVTT` terus di sisi klien sepadan 100% dengan format Nextcloud (sambil mengekalkan mod Minit/PDF untuk ejen `Meeting to PDF`).

### v2.2 — Penambahbaikan Ketepatan Minit & Ujian Produksi

* **Tajuk & Header Dokumen:** Pembuangan duplikasi kata berturut-turut (`MESYUARAT MESYUARAT`), sekatan awalan berganda, penapisan *prompt echo*, dan *fallback* tajuk deskriptif daripada pembukaan mesyuarat (Turn 1) bagi tajuk terlalu pendek.
* **Seksyen 4 (Tindakan Susulan):**
  * Pemisahan sempadan ayat (`_split_sentences`) untuk membuang soalan peralihan topik (`Seterusnya,`, `Bagaimana pula...`) daripada bocor ke tugasan.
  * Perlindungan ayat pasif `"akan di..."` di `main.py`, `pdf_generator.py`, dan `docx_generator.py` supaya pengesahan pasif tidak terpotong menjadi kata kerja tunggal (cth. `"Dikongsikan"`).
  * Validator deterministik tugasan (`>= 4` perkataan, tiada kata kerja kosong) + keutamaan penggabungan delegasi aktif dengan tarikh sasaran paling spesifik.
  * Penangkapan tarikh akhir relatif Melayu & Inggeris (`minggu depan`, `minggu hadapan`, `bulan depan`, `esok`, `lusa`, `hujung minggu ini`, `akhir bulan`).
* **Seksyen 3 (Keputusan) & Seksyen 2 (Perbincangan):**
  * Penyekatan positif palsu `"bersetuju"` melibatkan entiti luar (`akaun/pelanggan/vendor yang bersetuju`).
  * Penangkapan peraturan larangan/kelulusan dalaman (`supaya tidak ... tanpa kelulusan`, `tidak dibenarkan ... tanpa kelulusan`, `had maksimum ... tanpa kelulusan`) serta pengesahan pengerusi (`Setuju.`).
  * Penambahbaikan `clean_third_person_pronouns()` bagi menghapuskan ganti nama tergantung `"Pihaknya"` di awal ayat.
* **Ujian & Pengesahan:** Suite ujian dinaikkan daripada 35 kepada **39 ujian lulus (100%)** bersama pengesahan *end-to-end* pada `qwen3:4b-instruct-2507-q4_K_M`.

---

## 🚀 11. Deployment & Integration Guide (DevOps — `2enAI-Suite` ↔ LibreChat ↔ Nextcloud)

This section provides the production/staging deployment reference for DevOps engineers connecting this repository (**`2enAI-Suite` AI Backend & Tools**) with the customized **LibreChat** frontend (submenu + 2-Agent OpenAPI workflow + A2UI Canvas) and **Nextcloud** (WebDAV storage + PDF RAG sync).

### 11.1 Architecture & Component Overview

```mermaid
flowchart LR
    subgraph Frontend ["Customized LibreChat (Docker :3080)"]
        LC_UI["LibreChat Web UI & Submenu<br/>• Agent 1: Audio to VTT<br/>• Agent 2: VTT to Meeting Minutes PDF<br/>• A2UI Canvas Side Panel"]
        LC_MONGO[("chat-mongodb<br/>(LibreChat DB)")]
        LC_UP[("Shared Uploads Dir<br/>LIBRECHAT_UPLOADS_DIR")]
    end

    subgraph Backend ["2enAI-Suite AI Backend (Host / Container)"]
        AI["ai-service (FastAPI + 6 Rust PyO3 Crates)<br/>:8000"]
        OLLAMA["Ollama Local LLM<br/>qwen3:4b-instruct-2507-q4_K_M<br/>:11434 (loopback-only)"]
        RAG["nextcloud-rag-service<br/>(PDF Watcher + ChromaDB)<br/>:8001"]
    end

    subgraph ASR_Stack ["Optional External ASR Stack (ASR_BACKEND=external_api)"]
        ASR_API["asr-api (Spring Boot)<br/>:8081"]
        ASR_W["asr-tools Worker<br/>:8082"]
        TEMP["Temporal Server<br/>:7233 (UI :8233)"]
        PG[("asr-postgres :5432")]
        MINIO[("asr-minio :9000/:9001")]
    end

    subgraph Storage ["Nextcloud (Local Docker :8088 or Company Cloud HTTPS)"]
        NC_DAV["Nextcloud WebDAV<br/>/remote.php/dav/files/&lt;user&gt;/"]
    end

    LC_UI -->|"OpenAPI Tools & Canvas<br/>http://host.docker.internal:8000"| AI
    AI -.->|"Attachment lookup"| LC_UP
    AI -.->|"Optional attachment sync"| LC_MONGO
    AI -->|"3-call KV-cache LLM"| OLLAMA
    AI -->|"Optional external ASR"| ASR_API
    ASR_API --- TEMP --- ASR_W
    ASR_API --- PG
    ASR_API --- MINIO
    AI -->|"WebDAV MKCOL + PUT (.vtt)"| NC_DAV
    AI -->|"Writes generated_pdfs/"| RAG
    RAG -->|"WebDAV Sync (.pdf) + RAG Index"| NC_DAV
    RAG -->|"nomic-embed-text"| OLLAMA
```

#### Service & Port Map

| Component | Path / Container | Default Port | Purpose |
| :--- | :--- | :--- | :--- |
| **AI Microservice** | `ai-service/` (`uvicorn main:app`) | `8000` | Core FastAPI server, Whisper ASR, Ollama 3-call pipeline, Rust PyO3 crates, PDF/DOCX/VTT generation, A2UI Canvas API |
| **Ollama LLM** | Host `ollama serve` | `11434` | Local LLM inference (`qwen3:4b-instruct-2507-q4_K_M`) & embeddings (`nomic-embed-text`) |
| **LibreChat Frontend** | Customized LibreChat repo (Docker) | `3080` | Chat UI, custom submenu, 2-Agent OpenAPI actions, A2UI Canvas panel |
| **Nextcloud** | `nextcloud-local/docker-compose.yml` or Cloud | `8088` (local) / `443` | WebDAV storage for `.vtt` transcripts (`Transkrip_VTT`), synced `.pdf` minutes (`/Minit_Mesyuarat`), and optional ASR audio (`asr-poc`) |
| **Nextcloud RAG Service** | `nextcloud-rag-service/` (`app.py`) | `8001` | Watches `ai-service/generated_pdfs/`, uploads PDFs to Nextcloud WebDAV, and indexes into ChromaDB |
| **ASR API (Optional)** | `services/asr-api/` (`start_asr_api.ps1`) | `8081` | External ASR job orchestrator (Spring Boot + PostgreSQL `:5432` + Temporal `:7233`/:8233) |
| **ASR Tools Worker (Optional)** | `services/asr-tools/` (`start_worker.ps1`) | `8082` | Dedicated GPU/CPU Whisper worker (`persistent_worker.py`) |
| **MinIO (Optional)** | `services/docker-compose.yml` (`asr-minio`) | `9000` / `9001` | S3-compatible object store when `ASR_BACKEND=external_api` and `STORAGE_BACKEND=minio` |

---

### 11.2 Prerequisites & Environment Variables

#### System Prerequisites
* **Python 3.10+** (`ai-service/venv` and `nextcloud-rag-service/venv`)
* **Ollama** with models pulled:
  ```bash
  ollama pull qwen3:4b-instruct-2507-q4_K_M
  ollama pull nomic-embed-text   # Required if running nextcloud-rag-service
  ```
* **Docker & Docker Compose** (for LibreChat, `nextcloud-local`, and optional `services/docker-compose.yml`)
* **GPU (Recommended):** NVIDIA GPU with 4GB+ VRAM (CUDA). On 4GB VRAM, always set `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_NUM_CTX=4096`, `OLLAMA_FLASH_ATTENTION=1`, and `OLLAMA_KV_CACHE_TYPE=q4_0`.

#### `ai-service/.env` Reference (Copy from [`ai-service/.env.example`](ai-service/.env.example))

> [!CAUTION]
> **NEVER commit real passwords, App Passwords, or API tokens** into `.env.example`, `README.md`, or Git history. Always inject secrets via your deployment environment or untracked `.env` files.

| Variable | Example / Safe Placeholder | Description |
| :--- | :--- | :--- |
| `RUST_ANYTHING_MODE` | `new` | `new` enables all 6 compiled Rust PyO3 crates; `old` falls back to pure Python. |
| `OLLAMA_BASE_URL` / `OLLAMA_HOST` | `http://127.0.0.1:11434` | Ollama API endpoint. Enforced loopback-only (`127.0.0.1`, `localhost`, `::1`) by `validate_ollama_host()`. |
| `OLLAMA_ALLOW_NON_LOOPBACK` | `false` | Set `true` **only** if Ollama runs on a trusted private LAN/Docker host. |
| `OLLAMA_MODEL` | `qwen3:4b-instruct-2507-q4_K_M` | Local LLM model tag. |
| `OLLAMA_NUM_PARALLEL` | `1` | **Must be `1` on 4GB VRAM GPUs** to avoid CPU spillover/OOM. |
| `OLLAMA_NUM_CTX` | `4096` | Context window size (capped safely for 4GB VRAM). |
| `OLLAMA_FLASH_ATTENTION` | `1` | Enables Flash Attention in Ollama. |
| `OLLAMA_KV_CACHE_TYPE` | `q4_0` | Quantizes KV cache to fit 4GB VRAM. |
| `OLLAMA_TIMEOUT_SECONDS` | `900` | Per-request timeout for long transcripts. |
| `WHISPER_MODEL_SIZE` | `base` | `faster-whisper` model (`tiny`, `base`, `small`, `medium`, `large-v3`, `turbo`). |
| `WHISPER_DEVICE` | `cpu` | `cpu` or `cuda` (lazy-loaded on demand; 0 VRAM used for `.vtt` files). |
| `WHISPER_COMPUTE_TYPE` | `int8` | `int8` (CPU) or `float16` / `int8_float16` (CUDA). |
| `WHISPER_INITIAL_PROMPT` | `Mesyuarat rasmi dalam Bahasa Melayu dan Bahasa Inggeris.` | Optional decoding prompt to bias domain/Malay vocabulary. |
| `ASR_BACKEND` | `local_whisper` | `local_whisper` (default) or `external_api` (`asr-api` `:8081` + `asr-tools` `:8082`). |
| `ASR_API_BASE_URL` | `http://127.0.0.1:8081` | External ASR API base URL when `ASR_BACKEND=external_api`. |
| `STORAGE_BACKEND` | `minio` | `minio` or `nextcloud` for external ASR audio staging. |
| `MINIO_URL` / `MINIO_BUCKET` | `http://127.0.0.1:9000` / `asr-poc` | MinIO endpoint and bucket name. |
| `MINIO_ACCESS_KEY` / `MINIO_SECRET_KEY` | `REPLACE_WITH_MINIO_ACCESS_KEY` / `REPLACE_WITH_MINIO_SECRET_KEY` | MinIO credentials (placeholder only). |
| `NEXTCLOUD_URL` | `http://127.0.0.1:8088` | Nextcloud base URL (or `https://cloud.example.com`). |
| `NEXTCLOUD_USERNAME` | `REPLACE_WITH_NEXTCLOUD_USERNAME` | Nextcloud service account username. |
| `NEXTCLOUD_APP_PASSWORD` | `REPLACE_WITH_NEXTCLOUD_APP_PASSWORD` | Nextcloud App Password (generated in Nextcloud Security settings). |
| `NEXTCLOUD_VTT_FOLDER` | `Transkrip_VTT` | Target WebDAV folder for `.vtt` transcripts uploaded by `ai-service`. |
| `NEXTCLOUD_BASE_PATH` | `asr-poc` | Target WebDAV folder for audio staging when `STORAGE_BACKEND=nextcloud`. |
| `LIBRECHAT_UPLOADS_DIR` | `/path/to/LibreChat/uploads` | Host path to LibreChat's uploaded attachments directory. |
| `LIBRECHAT_MONGO_SYNC` | `1` | Enables attachment metadata lookup from LibreChat MongoDB (`0` to disable). |
| `LIBRECHAT_MONGO_CONTAINER` / `LIBRECHAT_MONGO_DB` | `chat-mongodb` / `LibreChat` | Docker container name and DB name for LibreChat MongoDB. |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | Public base URL used to build `pdf_download_url`, `docx_download_url`, `vtt_download_url`, and `canvas_url`. |

#### `nextcloud-rag-service/.env` Reference (Copy from [`nextcloud-rag-service/.env.example`](nextcloud-rag-service/.env.example))
* `NEXTCLOUD_BASE_URL`, `NEXTCLOUD_USERNAME`, `NEXTCLOUD_PASSWORD` (`REPLACE_WITH_NEXTCLOUD_APP_PASSWORD`), `NEXTCLOUD_TARGET_FOLDER=/Minit_Mesyuarat`, `NEXTCLOUD_VERIFY_TLS=true`
* `WATCH_PDF_DIR=<path-to>/ai-service/generated_pdfs`, `POLL_INTERVAL_SECONDS=10`
* `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_EMBED_MODEL=nomic-embed-text`
* `SERVICE_HOST=0.0.0.0`, `SERVICE_PORT=8001`

---

### 11.3 Connecting to LibreChat (Submenu, OpenAPI Agents & A2UI Canvas)

1. **Docker-to-Host Networking:**
   Because LibreChat runs in Docker (`:3080`) while `ai-service` runs on the host (`:8000`), configure the OpenAPI server URL in LibreChat as:
   ```yaml
   servers:
     - url: http://host.docker.internal:8000
   ```
   Ensure `ai-service` binds to `0.0.0.0:8000` (default in `start_rust.bat`) and that `PUBLIC_BASE_URL` is reachable by the user's browser (e.g., `http://localhost:8000` or your reverse-proxy HTTPS URL).

2. **Shared Uploads & Attachment Resolution:**
   Mount/point `LIBRECHAT_UPLOADS_DIR` to LibreChat's `uploads/` directory. When a user attaches a file in LibreChat and triggers an agent with `{"file_name": "recent"}`, `ai-service` resolves the latest attachment via directory scan (depth 4) boosted by LibreChat's MongoDB attachment timestamps (`LIBRECHAT_MONGO_SYNC=1`).

3. **Register the 2 Submenu Agents in LibreChat:**
   Full system instructions and OpenAPI 3.1 YAML schemas are maintained in [`ai-service/LIBRECHAT_2_AGENT_SPECS.md`](ai-service/LIBRECHAT_2_AGENT_SPECS.md):
   * **Agent 1 (`Audio to VTT`):**
     * Endpoint: `POST /api/v1/tools/transcribe-to-vtt`
     * Request Payload:
       ```json
       { "file_name": "recent", "language": "ms" }
       ```
     * Key Response Fields: `vtt_download_url`, `filename`, `duration_seconds`, `language`, `segment_count`, `preview`, `nextcloud_uploaded`, `nextcloud_path`, `job_id`, `canvas_url`.
   * **Agent 2 (`VTT to Meeting Minutes PDF`):**
     * Endpoints: `POST /api/v1/tools/process-meeting` and `GET /api/v1/tools/list-meetings`
     * Request Payload:
       ```json
       {
         "file_name": "meeting_17.vtt",
         "conversation_id": "<optional-librechat-conversation-id>",
         "meeting_title": "<optional-custom-title>"
       }
       ```
     * Key Response Fields: `title`, `executive_summary`, `key_decisions`, `action_items`, `pdf_download_url`, `docx_download_url`, `markdown_minutes`, `job_id`, `canvas_url`.

4. **A2UI Interactive Canvas Side Panel:**
   LibreChat's customized UI loads the A2UI Canvas script from `ai-service/static/a2ui-canvas.js` and communicates with:
   * `GET /api/v1/canvas/{job_id}/surface` — fetches audio URL, VTT cues, and job metadata.
   * `POST /api/v1/canvas/{job_id}/action` — executes user edits and `save_vtt_nextcloud` actions.

---

### 11.4 Connecting to Nextcloud (WebDAV Storage & PDF Sync)

This repository integrates with Nextcloud via standard **WebDAV** (no custom Nextcloud PHP app required):

1. **VTT Transcripts (`ai-service/main.py` → `_upload_vtt_to_nextcloud`):**
   * Whenever `NEXTCLOUD_URL`, `NEXTCLOUD_USERNAME`, and `NEXTCLOUD_APP_PASSWORD` are set, `POST /api/v1/tools/transcribe-to-vtt` and the A2UI Canvas `save_vtt_nextcloud` action automatically create `NEXTCLOUD_VTT_FOLDER` (`MKCOL`) and upload the `.vtt` file (`PUT`) to:
     ```text
     {NEXTCLOUD_URL}/remote.php/dav/files/{NEXTCLOUD_USERNAME}/{NEXTCLOUD_VTT_FOLDER}/{filename}.vtt
     ```
2. **External ASR Audio Staging (`ai-service/asr_client.py`):**
   * When `ASR_BACKEND=external_api` and `STORAGE_BACKEND=nextcloud`, source audio files are uploaded to Nextcloud WebDAV under `{NEXTCLOUD_BASE_PATH}` (default `asr-poc`) before dispatching the ASR job.
3. **Generated PDF Minutes Sync & RAG (`nextcloud-rag-service/`):**
   * `nextcloud-rag-service` polls `WATCH_PDF_DIR` (`ai-service/generated_pdfs/`) every `POLL_INTERVAL_SECONDS` (default `10s`), uploads new PDF minutes via WebDAV to `NEXTCLOUD_TARGET_FOLDER` (`/Minit_Mesyuarat`), tracks state in `sync_state.sqlite3`, and indexes the PDF text into ChromaDB using `nomic-embed-text`.
   * For local development, spin up the bundled Nextcloud container:
     ```powershell
     docker compose -f nextcloud-local/docker-compose.yml up -d
     ```
     For production/company Nextcloud, point `NEXTCLOUD_URL` / `NEXTCLOUD_BASE_URL` to your HTTPS Nextcloud instance and use a dedicated **App Password**.

---

### 11.5 Running the Services & Post-Deploy Verification

#### Option A: One-Click Local Stack Launcher (Windows)
```powershell
.\Jalankan_PLAUD_RUST.bat
```
Starts Ollama (`:11434`), `ai-service` in Rust PyO3 mode (`:8000`), LibreChat (`:3080`), Nextcloud Local (`:8088`), Nextcloud RAG (`:8001`), and the optional ASR stack (`:8081` / `:8082`).

#### Option B: Step-by-Step Service Startup (DevOps / CI / Server)
```powershell
# 1. Start Ollama with 4GB-safe GPU settings
$env:OLLAMA_NUM_PARALLEL="1"
$env:OLLAMA_CONTEXT_LENGTH="4096"
$env:OLLAMA_FLASH_ATTENTION="1"
$env:OLLAMA_KV_CACHE_TYPE="q4_0"
ollama serve

# 2. Start AI Microservice (FastAPI + 6 Rust PyO3 crates on :8000)
cd ai-service
$env:RUST_ANYTHING_MODE="new"
.\venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000

# 3. (Optional) Start Nextcloud RAG & PDF Sync Service (:8001)
cd ..\nextcloud-rag-service
.\venv\Scripts\python.exe -m uvicorn app:app --host 0.0.0.0 --port 8001

# 4. (Optional) Start External ASR Stack (only if ASR_BACKEND=external_api)
docker compose -f ..\services\docker-compose.yml up -d
# Start Temporal, asr-api (:8081), and asr-tools worker (:8082):
powershell -ExecutionPolicy Bypass -File ..\services\start_asr_api.ps1
cd ..\services\asr-tools && .\install\start_worker.ps1
```

#### Post-Deploy Smoke Test & 69 Automated Unit Tests
Run these checks immediately after deployment:
```powershell
# 1. Verify live service health endpoints
curl.exe -s http://localhost:8000/health
curl.exe -s http://localhost:8001/health       # if nextcloud-rag-service is enabled
curl.exe -s http://127.0.0.1:8081/actuator/health  # if external asr-api is enabled

# 2. Run all 69 unit, integration & adversarial tests (65 + 4)
.\ai-service\venv\Scripts\python.exe test_production_verification.py
.\ai-service\venv\Scripts\python.exe test_adversarial_domains.py
```
Expected result: `Ran 65 tests ... OK` and `Ran 4 tests ... OK` (**69/69 passed**).
