# Panduan Migrasi ke Nextcloud Cloud Company (Handoff Checklist)

Dokumen ini menerangkan **apa yang perlu disetkan apabila berpindah daripada Nextcloud Local POC (`http://localhost:8088`) kepada Nextcloud Cloud Company (Production)** tanpa mengubah kod teras `ai-service` atau `nextcloud-rag-service`.

---

## 1. Format Endpoint WebDAV Syarikat

Apabila berpindah ke pelayan Nextcloud Cloud Company, hanya **4 nilai utama** dalam `nextcloud-rag-service/.env` perlu ditukar:

```env
NEXTCLOUD_BASE_URL=https://cloud.syarikat-anda.com
NEXTCLOUD_USERNAME=svc_minit_ai
NEXTCLOUD_PASSWORD=<APP_PASSWORD_NEXTCLOUD_SAHAJA>
NEXTCLOUD_TARGET_FOLDER=/Minit_Mesyuarat
NEXTCLOUD_VERIFY_TLS=true
```

Format endpoint WebDAV yang digunakan secara automatik oleh `webdav_sync.py`:
- **Root WebDAV:** `https://<domain-nextcloud>/remote.php/dav/files/<username>/`
- **Folder sasaran:** `https://<domain-nextcloud>/remote.php/dav/files/<username>/Minit_Mesyuarat/`
- **Nota Subpath:** Jika Nextcloud syarikat dipasang di bawah subpath (contoh: `https://portal.syarikat.com/nextcloud`), tetapkan `NEXTCLOUD_BASE_URL=https://portal.syarikat.com/nextcloud` (tanpa `/` di hujung).

---

## 2. Akaun Servis Khusus (Service Account) & App Password

**JANGAN gunakan akaun admin peribadi atau kata laluan log masuk SSO/LDAP utama.**

1. Minta pentadbir IT mencipta satu akaun servis khusus, contohnya:
   - Username: `svc_minit_ai`
   - Group: `AI_Minutes_Archiver` (akses terhad kepada folder minit sahaja).
2. Log masuk ke Nextcloud sebagai `svc_minit_ai` → **Settings (Personal)** → **Security** → **Devices & sessions**.
3. Di bahagian **Create new app password**, masukkan nama peranti (contoh: `LibreChat-RAG-Sync`) dan klik **Create new app password**.
4. Salin kata laluan yang dijana ke dalam `NEXTCLOUD_PASSWORD` di `.env`.
   - Kelebihan App Password:
     - Tetap berfungsi walaupun akaun mengaktifkan **2FA / MFA / SAML / SSO**.
     - Boleh dibatalkan (*revoke*) bila-bila masa tanpa menukar kata laluan utama.
     - Audit log Nextcloud akan merekod aktiviti khusus di bawah nama token `LibreChat-RAG-Sync`.

---

## 3. Struktur Folder Sasaran (Target Folder Hierarchy)

Cadangan hierarki folder yang kemas dan serasi dengan pengindeksan RAG:

```text
/Minit_Mesyuarat/
├── 2026/
│   ├── Q1/
│   ├── Q2/
│   └── ...
└── (atau flat di /Minit_Mesyuarat/ bagi fasa permulaan)
```

- Jika syarikat menggunakan **Group Folders** (aplikasi Nextcloud *Group folders*):
  - Contoh laluan WebDAV: `/Minit_Mesyuarat` atau `/Jabatan_Operasi/Minit_Mesyuarat`.
  - Pastikan `svc_minit_ai` mempunyai kebenaran **Read + Create + Update** (tidak perlu hak Delete untuk keselamatan data).
- Jika ingin mengindeks subfolder secara rekursif pada masa hadapan, tukar `Depth: 1` kepada carian subfolder terkawal mengikut jabatan.

---

## 4. HTTPS / TLS, Sijil Dalaman & IP Allowlist / Firewall

1. **HTTPS Wajib (`NEXTCLOUD_VERIFY_TLS=true`):**
   - Pastikan Nextcloud Production menggunakan sijil TLS yang sah (Let's Encrypt / CA rasmi).
   - Jika syarikat menggunakan **Internal Corporate CA (self-signed root CA)**, eksport sijil `.pem` CA syarikat dan tetapkan pembolehubah persekitaran `SSL_CERT_FILE` atau `REQUESTS_CA_BUNDLE` pada pelayan Python daripada mematikan `NEXTCLOUD_VERIFY_TLS`.
2. **Firewall & IP Allowlist:**
   - **Outbound dari pelayan RAG (`port 8001`):** Benarkan trafik HTTPS keluar (`TCP 443`) ke domain Nextcloud syarikat (`cloud.syarikat-anda.com`).
   - **Inbound ke Nextcloud (jika ada WAF / Cloudflare / IP restriction):** Masukkan IP statik pelayan `nextcloud-rag-service` ke dalam *IP allowlist* dan benarkan kaedah HTTP WebDAV: `PROPFIND`, `MKCOL`, `GET`, `PUT`.
   - **Rate Limiting / Brute-Force Protection Nextcloud:** Pastikan IP pelayan RAG tidak disekat oleh app *Brute-force settings* Nextcloud (boleh dimasukkan ke *Trusted Proxies / Whitelist* oleh admin Nextcloud).
3. **Had Saiz Fail & Timeout:**
   - Fail PDF minit mesyuarat lazimnya < 5 MB (jauh di bawah had lalai Nextcloud 512 MB), namun pastikan *reverse proxy* (Nginx/Apache) tidak menamatkan sambungan WebDAV sebelum 60 saat.

---

## 5. Nextcloud Webhook / Flow vs. Scheduled Polling Sync

| Pendekatan | Kelebihan | Kekurangan | Bila Sesuai Digunakan |
|---|---|---|---|
| **Scheduled Polling (Semasa — setiap 10s / 60s)** | Sifar konfigurasi di pihak Nextcloud Cloud; berfungsi di belakang firewall syarikat tanpa perlu membuka port masuk (*inbound*). | Kelewatan kecil mengikut selang polling; trafik `PROPFIND` berkala (sangat ringan jika guna ETag). | **Disyorkan untuk fasa permulaan & persekitaran korporat tertutup.** Untuk Cloud production, naikkan `POLL_INTERVAL_SECONDS=60` atau `300`. |
| **Nextcloud Webhook / Flow (`webhook_listeners` / `workflow_script`)** | Pengindeksan masa nyata (*near real-time*) sebaik sahaja fail dimuat naik atau disunting oleh staf di Nextcloud Web. | Memerlukan Nextcloud Cloud memanggil URL masuk ke pelayan RAG (perlu reverse proxy HTTPS + secret token pengesahan). | Sesuai untuk skala besar apabila ramai staf memuat naik dokumen secara manual terus ke Nextcloud setiap minit. |

---

## 6. Pengasingan Folder & Kawalan Akses (RBAC Folder Isolation)

Apabila sistem digunakan oleh pelbagai jabatan (contoh: Kewangan, HR, IT, Pengurusan Tertinggi):

1. **Jangan campurkan dokumen sulit dan umum dalam satu koleksi ChromaDB yang sama.**
2. **Struktur Pengasingan Disyorkan:**
   - Cipta folder berasingan di Nextcloud mengikut tahap akses:
     - `/Minit_Mesyuarat/Umum`
     - `/Minit_Mesyuarat/Kewangan`
     - `/Minit_Mesyuarat/HR_Sulit`
   - Asingkan koleksi ChromaDB (atau metadata `department` + penapis `where={"department": ...}` pada carian RAG).
   - Cipta **Service Account berasingan** (atau kongsi folder terhad sahaja kepada `svc_minit_ai`) supaya akaun RAG secara fizikal **tidak boleh membaca** folder sulit seperti gaji/HR kecuali dibenarkan secara rasmi.
3. **Semakan Pematuhan & Keselamatan:**
   - Simpan fail `.env` dengan kebenaran fail ketat (hanya pengguna servis boleh baca) dan jangan commit `.env` ke Git.
   - Semua pemprosesan embedding (`nomic-embed-text`) dan pangkalan data vektor (`chroma_db`) kekal **100% setempat (on-premise)** — tiada kandungan minit mesyuarat dihantar ke API awan pihak ketiga.

---

## 7. Senarai Semak Pantas Sebelum Go-Live Cloud

- [ ] Akaun servis `svc_minit_ai` + **App Password** telah dijana dan diuji.
- [ ] Folder sasaran `/Minit_Mesyuarat` wujud dan hak `Read/Create/Update` disahkan.
- [ ] `NEXTCLOUD_BASE_URL`, `NEXTCLOUD_USERNAME`, `NEXTCLOUD_PASSWORD`, `NEXTCLOUD_TARGET_FOLDER` dikemas kini dalam `.env`.
- [ ] `NEXTCLOUD_VERIFY_TLS=true` disahkan lulus tanpa ralat sijil.
- [ ] `POLL_INTERVAL_SECONDS` diselaraskan (cth. `60` saat untuk Cloud).
- [ ] Ujian `GET http://localhost:8001/health` menunjukkan `"status": "ok"` & `"nextcloud_reachable": true`.
- [ ] Ujian `POST http://localhost:8001/api/v1/sync-now` berjaya memuat naik & mengindeks fail ujian.
- [ ] Ujian `POST http://localhost:8001/api/v1/tools/search-nextcloud` memulangkan petikan tepat dengan pautan `https://cloud.syarikat-anda.com/...`.
