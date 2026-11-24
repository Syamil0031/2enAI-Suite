# PLAUD NOTE Clone - PHP & MySQL Backend (Fasa 2)

Backend ini menyediakan REST API berasaskan PHP & MySQL untuk menyimpan fail audio, memanggil Python AI Microservice, dan menguruskan rekod minit mesyuarat.

---

## 📁 Struktur Fail
```text
backend/
├── api/
│   ├── upload.php             # Menerima audio/VTT/JSON, semak MIME sebenar, panggil AI, simpan ke DB
│   ├── meetings.php           # Senarai mesyuarat & carian
│   ├── meeting_detail.php     # Butiran mesyuarat (GET) & Padam fail/rekod secara selamat (DELETE)
│   ├── update_action_item.php # Kemas kini status tindakan (pending / completed) dengan semakan ID
│   └── health.php             # Semakan kesihatan MySQL & Python AI Microservice
├── config/
│   ├── database.php           # Sambungan PDO MySQL (menyokong parameter $throwOnError)
│   └── cors.php               # CORS headers & helper fungsi JSON
├── database/
│   └── schema.sql             # Skrip SQL untuk jadual meetings & action_items
├── services/
│   ├── AIServiceClient.php    # Klien cURL ke FastAPI dengan laluan auto-wakeup relatif dinamik
│   ├── VttParser.php          # Parser WebVTT (.vtt) yang mengekalkan baris penutur (\n)
│   └── JsonTranscriptParser.php # Parser transkrip JSON (.json) yang mengekalkan baris penutur (\n)
├── uploads/
│   └── audio/                 # Folder simpanan fail audio (.htaccess dilindungi)
└── setup_db.php               # Skrip automatik cipta database & jadual
```

---

## 🚀 Langkah Konfigurasi UniServerZ / XAMPP

### 1. Letakkan Folder di Web Server Root
Pastikan folder projek ini diletakkan di dalam folder `www` (UniServerZ) atau `htdocs` (XAMPP).
Contoh laluan UniServerZ: `C:\UniServerZ\www\AI Minute Meeting pdf\backend`

### 2. Hidupkan Apache & MySQL
Buka **UniController** di `C:\UniServerZ` (atau XAMPP Control Panel), dan pastikan Apache dan MySQL aktif (Status: Running).

### 3. Cipta Database Secara Automatik
Jalankan skrip penyediaan database melalui pelayar web anda di URL:
👉 **`http://localhost/AI%20Minute%20Meeting%20pdf/backend/setup_db.php`**
(Atau melalui CLI: `php setup_db.php`)

Skrip ini akan secara automatik mencipta pangkalan data `plaud_db` dan semua jadual yang diperlukan (`meetings` & `action_items`).

*(Atau jika anda suka menggunakan phpMyAdmin, import terus fail `database/schema.sql` di `http://localhost/phpmyadmin`)*.
