# VidForge

Tool web lokal untuk generate video pendek (9:16) dengan arsitektur modul/plugin.

## Fitur
- **Auto-discovery Modul**: Cukup tambah folder di `modules/<nama_modul>/module.py` dan restart app — sidebar dan form input dibuat otomatis.
- **Background Job Queue**: Status `queued` / `running` / `done` / `error` dengan progress persen dan pesan tahap, hasil tersimpan di `outputs/<job_id>/`.
- **Abstraksi LLM & TTS**: Ganti provider (`mock`, `openai`, atau endpoint OpenAI-compatible) lewat `.env`.
- **Hasil Siap Pakai**: Grid preview video 9:16, tombol download, judul, caption, dan hashtag.

## Prasyarat

### 1. Python 3.11+
Pastikan Python 3.11 atau lebih baru sudah terpasang.

### 2. FFmpeg
VidForge membutuhkan `ffmpeg` untuk merender video.
- **Windows**: `winget install Gyan.FFmpeg` (atau download dari https://www.gyan.dev/ffmpeg/builds/ lalu tambahkan folder `bin/` ke PATH).
- **macOS**: `brew install ffmpeg`
- **Linux (Ubuntu/Debian)**: `sudo apt update && sudo apt install -y ffmpeg`

Cek instalasi:
```bash
ffmpeg -version
```

## Cara Menjalankan

1. Buat virtual environment & install dependencies:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS/Linux:
   # source .venv/bin/activate

   pip install -r requirements.txt
   ```

2. Salin konfigurasi contoh:
   ```bash
   cp .env.example .env
   ```
   Secara default `.env.example` menggunakan `LLM_PROVIDER=mock` dan `TTS_PROVIDER=mock` agar bisa langsung dicoba tanpa API key.

3. Jalankan server:
   ```bash
   python app.py
   ```
   Buka browser ke `http://127.0.0.1:8000`.

## Menambah Modul Baru
Buat folder `modules/<nama_modul>/module.py` yang mengekspor:
- `NAME`: Nama modul di sidebar
- `DESCRIPTION`: Deskripsi singkat
- `INPUT_SCHEMA`: List konfigurasi field form (`name`, `label`, `type`, `required`, `default`, `options`)
- `run(input_data, job)`: Fungsi yang memanggil `job.update(percent, stage)` dan mengembalikan `{"videos": [{"filename", "url", "title", "caption", "hashtags"}]}`.
