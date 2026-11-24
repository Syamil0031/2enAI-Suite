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

Sistem klon PLAUD NOTE **100% *self-hosted* dan *offline-first*** untuk pemprosesan rakaman audio/video serta transkrip mesyuarat (Bahasa Melayu & Bahasa Inggeris), analisis kandungan berasaskan AI tempatan (**Ollama `qwen2.5:3b`**), lapisan pascapemprosesan deterministik anti-halusinasi, dan penjanaan minit mesyuarat rasmi piawaian **SV / JPA / MAMPU Malaysia** dalam dwi-format **PDF Rasmi** dan **Microsoft Word (`.docx`)**.

---

## 🔄 1. Aliran Pipeline End-to-End (Gambaran Keseluruhan)

Sistem memproses input audio, video, atau transkrip sehingga menghasilkan dokumen minit mesyuarat rasmi melalui **7 fasa automatik**:

```mermaid
flowchart TD
    A["1. Input Fail Mesyuarat<br/>• Audio/Video: .mp3, .wav, .m4a, .mp4, .ogg, .webm<br/>• Transkrip: .vtt (WebVTT), .json, .txt<br/>• Resolusi Fail Selamat & Semakan Path Traversal"] --> B{"Jenis Input?"}

    B -- "Audio / Video" --> C["2A. Transkripsi Tempatan (faster-whisper)<br/>• Non-blocking via asyncio.to_thread<br/>• Penapis VAD (buang senyap/bising)<br/>• Auto-kesan Bahasa Melayu / Inggeris + Timestamp"]
    B -- "Transkrip (.vtt / .json / .txt)" --> D["2B. Parser Transkrip Deterministik<br/>• Kekalkan sempadan giliran penutur<br/>• Ekstrak senarai peserta (extract_explicit_speakers)<br/>• Segmentasi topik kronologi (segment_transcript_into_topics)"]

    C --> E["3. Quality Gate Transkrip<br/>• Semak panjang minimum (&ge;15 perkataan)<br/>• Kesan gelung pengulangan/halusinasi Whisper (&le;40%)"]
    D --> E

    E --> F["4. Ekstraksi Berstruktur LLM (Ollama — qwen2.5:3b)<br/>• Structured Output (SV_MINUTES_JSON_SCHEMA)<br/>• temperature=0.0, repeat_penalty=1.15, num_ctx=4096<br/>• Pembaikan JSON terpotong (repair_truncated_json)<br/>• Semakan Seksyen 4 + Auto-Retry jika placeholder/kata kerja tunggal"]

    F --> G["5. Pipeline Pascapemprosesan Deterministik<br/>normalize_sv_minutes_pipeline()<br/>• 100% Topic-Agnostic & Grounded pada Transkrip<br/>• Anti-Halusinasi, Segmentasi Kronologi, Penggabungan Tugasan<br/>• Sapuan Global &lt;PLACEHOLDER&gt;"]

    G --> H["6. Penjanaan Dokumen Dwi-Format (Thread-Safe)<br/>• ReportLab (pdf_generator.py) &rarr; PDF Rasmi<br/>• python-docx (docx_generator.py) &rarr; Word (.docx) Boleh Diedit"]

    H --> I["7. Hasil & Edaran<br/>• Ringkasan Markdown dalam LibreChat / UI<br/>• Pautan Muat Turun PDF & Word (.docx)"]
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
        FastAPI -->|Structured Extraction| Ollama["Ollama Local LLM (qwen2.5:3b)"]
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
1. **AI Microservice (`ai-service/`):** Dibina dengan **FastAPI**, **faster-whisper**, **Ollama (`qwen2.5:3b`)**, **ReportLab**, dan **python-docx**. Menguruskan transkripsi *non-blocking*, ekstraksi JSON berstruktur, pascapemprosesan deterministik, serta penjanaan PDF & Word.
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

---

## 📁 5. Struktur Direktori

```text
AI Minute Meeting pdf/
├── ai-service/                        # Pelayan mikro AI (FastAPI, Whisper, Ollama, PDF & DOCX)
│   ├── main.py                        # API teras, skema JSON, LLM orchestration & normalize_sv_minutes_pipeline()
│   ├── pdf_generator.py               # Penjana PDF rasmi piawaian SV (ReportLab, thread-safe)
│   ├── docx_generator.py              # Penjana dokumen Word (.docx) boleh disunting (python-docx)
│   ├── requirements.txt               # Senarai kebergantungan Python
│   ├── .env.example                   # Templat konfigurasi persekitaran
│   ├── start.bat / start.ps1          # Pelancar pantas AI Microservice
│   ├── test_service.py                # Skrip diagnostik kesihatan pelayan
│   ├── generated_pdfs/                # Output fail PDF yang dijana
│   └── generated_docs/                # Output fail Word (.docx) yang dijana
├── backend/                           # Pelayan API PHP (UniServerZ / Apache / MySQL)
│   ├── api/                           # Endpoint REST API PHP (upload, meetings, meeting_detail, update_action_item, health)
│   ├── config/                        # Konfigurasi PDO MySQL & CORS
│   ├── services/                      # AIServiceClient, VttParser & JsonTranscriptParser
│   └── database/                      # Skrip skema pangkalan data MySQL
├── test_production_verification.py    # 35+ ujian unit & integrasi pengesahan produksi (anti-overfitting, grounding, keselamatan, API)
├── test_adversarial_domains.py        # 4 ujian domain tidak pernah dilihat (Akademik, Perundangan, Standup, DevOps Manglish)
├── Jalankan_PLAUD.bat / .ps1          # Master Fast Launcher (AI Microservice + LibreChat)
├── Cipta_Pintasan_Desktop.bat         # Skrip pintasan desktop 1-klik
└── README.md                          # Dokumentasi utama projek
```

---

## ⚡ 6. Permulaan Pantas (Quick Start)

### Keperluan Sistem
* **OS:** Windows 10 / 11 (64-bit)
* **Python:** 3.10+ (persekitaran maya tersedia di `ai-service/venv`)
* **Ollama:** Pastikan model `qwen2.5:3b` telah dipasang:
  ```bash
  ollama pull qwen2.5:3b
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

Projek ini dilengkapi suite ujian automatik merangkumi **39 ujian unit, integrasi & adversarial** (`test_production_verification.py` + `test_adversarial_domains.py`):

```powershell
# Semakan sintaks Python
.\ai-service\venv\Scripts\python.exe -m py_compile ai-service/main.py ai-service/pdf_generator.py ai-service/docx_generator.py

# Jalankan keseluruhan 39 ujian automatik
.\ai-service\venv\Scripts\python.exe -m unittest discover -s . -p "test_*.py" -v
```

### Skop Ujian Yang Disahkan (39/39 Lulus)
* **Sifar *Benchmark Overfitting*:** Imbasan kod sumber memastikan tiada kata kunci/nama khusus domain di-*hardcode* serta ujian adversarial merentas 4 domain baharu (Akademik, Perundangan, Standup Harian, DevOps Manglish).
* **Grounding & Anti-Halusinasi:** Penyekatan tarikh/zon masa/platform/peserta palsu, sapuan global `<PLACEHOLDER>`, pembetulan penyongsangan perbandingan angka (`ke bawah` vs `melebihi`), dan pemeliharaan status *menunggu kelulusan*.
* **Ketepatan Tajuk, Seksyen 2, 3 & 4:** Pencegahan tajuk berulang (`MESYUARAT MESYUARAT`) + *fallback* tujuan pembukaan, segmentasi topik kronologi, pengecualian `"bersetuju"` pihak luar, penangkapan larangan dasar + `"Setuju."`, penghapusan `"Pihaknya"` tergantung, pemisahan ayat berbilang + tarikh akhir relatif (`minggu depan`, `lusa`, `akhir bulan`), serta perlindungan ayat pasif (`akan dikongsikan`) + keutamaan penggabungan delegasi aktif.
* **Keselamatan & Konkurensi:** Sekatan *path traversal* (HTTP 403), pengasingan `NumberedCanvas` ReportLab (*thread-safe*), pembaikan JSON terpotong, transkripsi Whisper *non-blocking*, dan kontrak penuh endpoint FastAPI.

---

## 📝 10. Rekod Kemas Kini Terkini (v2.2)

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
* **Ujian & Pengesahan:** Suite ujian dinaikkan daripada 35 kepada **39 ujian lulus (100%)** bersama pengesahan *end-to-end* pada `qwen2.5:3b`.
