# Crypto Signal Telegram Bot

Bot pemantauan pasar cryptocurrency berbasis **Binance Spot** yang menganalisis pergerakan harga menggunakan indikator teknikal dan mengirimkan ringkasan kondisi pasar serta sinyal **BUY, SELL, atau HOLD** melalui Telegram.

Proyek ini berfokus pada pemantauan dan analisis. Bot **tidak mengeksekusi transaksi**, tidak mengirim order ke exchange, dan tidak mengelola dana pengguna.

## Fitur Utama

- Memantau 5 pasangan aset: `BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XRPUSDT`, dan `BNBUSDT`.
- Mengolah data pada timeframe `5m`, `15m`, dan `1h`.
- Mengambil dan memperbarui data pasar Binance melalui REST API dan WebSocket.
- Menyimpan data pasar, hasil perhitungan indikator, status sinyal, dan riwayat event ke PostgreSQL.
- Menghasilkan keputusan BUY, SELL, atau HOLD dengan pendekatan **Multi-Timeframe Reversal Confirmation v3.0**.
- Mengirim pemberitahuan sinyal melalui Telegram.
- Mengirim laporan kondisi pasar secara berkala.
- Memeriksa kelengkapan, urutan, dan kesegaran data sebelum evaluasi sinyal.

## Strategi Analisis v3.0

Strategi menggunakan tiga timeframe dengan tanggung jawab yang berbeda:

| Timeframe | Peran | Tujuan |
|---|---|---|
| `1h` | Trend Context | Mengidentifikasi tren sebelumnya dan tanda-tanda pelemahan atau kejenuhan tren (*exhaustion*) yang dapat mendahului pembalikan. |
| `15m` | Reversal Setup | Mengidentifikasi bukti awal bahwa kondisi pasar mulai membentuk peluang pembalikan arah. |
| `5m` | Reversal Trigger | Memeriksa konfirmasi pemicu pembalikan sebelum keputusan sinyal dibuat. |

### Indikator yang digunakan

- **EMA 20 dan EMA 50** — membaca struktur dan arah pergerakan harga.
- **RSI 14** — mengukur momentum dan kondisi jenuh beli/jenuh jual.
- **MACD** — mengamati perubahan momentum melalui MACD Line, Signal Line, dan Histogram.
- **Bollinger Bands** — mengamati posisi harga terhadap batas atas dan bawah volatilitas.
- **ADX 14, +DI, dan -DI** — membaca kekuatan tren serta arah dominasi pergerakan.

### Mekanisme konfirmasi

1. Timeframe 1h digunakan untuk membaca tren sebelumnya dan mencari tanda-tanda exhaustion. Konteks ini membantu menilai apakah potensi pembalikan memiliki latar belakang yang masuk akal.
2. Timeframe 15m harus menunjukkan bukti *reversal setup* yang cukup.
3. Timeframe 5m harus menunjukkan bukti *reversal trigger* sebagai konfirmasi yang lebih dekat dengan waktu keputusan.
4. Bukti teknikal dikelompokkan ke dalam bukti harga/struktur dan bukti momentum/arah. Keputusan tidak hanya bergantung pada satu indikator.
5. Setiap kelompok indikator memberikan kontribusi bullish, netral, atau bearish. Skor bukti berada pada rentang `-5` sampai `+5`.
6. Sinyal BUY atau SELL hanya dikeluarkan ketika persyaratan skor dan konfirmasi antarkelompok bukti terpenuhi. Kondisi yang belum terkonfirmasi menghasilkan HOLD.

**HOLD merupakan keputusan yang disengaja**, bukan kesalahan proses. HOLD digunakan ketika bukti belum cukup, konfirmasi antar-timeframe tidak selaras, atau kualitas data belum memenuhi persyaratan evaluasi.

### Validasi data dan pencegahan sinyal berulang

- Evaluasi menggunakan candle yang sudah ditutup, bukan candle yang masih terbentuk.
- Data diperiksa terhadap kelengkapan riwayat, kontinuitas candle, dan kesegaran antar-timeframe.
- Data yang tidak lengkap, memiliki jeda, atau sudah terlalu tertinggal tidak digunakan untuk menghasilkan sinyal baru yang seolah-olah valid.
- Bukti setup dan trigger memiliki masa berlaku agar konfirmasi yang sudah terlalu lama tidak terus digunakan.
- Maksimal satu event keputusan dicatat untuk setiap pasangan aset, candle 5 menit, dan versi strategi.
- Pemberitahuan sinyal difokuskan pada perubahan menuju BUY atau SELL. Status HOLD tetap dapat dilihat dalam laporan pasar berkala.
- Pada aktivasi strategi v3.0, status awal setiap pasangan aset ditetapkan sebagai HOLD pada snapshot 5m terakhir yang telah diproses. Sistem tidak membuat ulang sinyal historis sebelum titik awal tersebut.

## Pasangan Aset dan Timeframe

**Pasangan aset**

| Simbol | Pasangan |
|---|---|
| BTCUSDT | Bitcoin / TetherUS |
| ETHUSDT | Ethereum / TetherUS |
| SOLUSDT | Solana / TetherUS |
| XRPUSDT | XRP / TetherUS |
| BNBUSDT | BNB / TetherUS |

**Timeframe:** `5m`, `15m`, dan `1h` untuk setiap pasangan aset, sehingga terdapat 15 kombinasi simbol-timeframe yang dipantau.

## Arsitektur Proyek

Gambaran tanggung jawab modul utama:

| Modul | Tanggung jawab |
|---|---|
| `collector/` | Mengambil data historis melalui REST API dan menerima pembaruan candle melalui WebSocket Binance. |
| `indicators/` | Menghitung indikator teknikal dari data candle. |
| `services/` | Mengorkestrasi pemrosesan indikator, evaluasi sinyal, dan laporan pasar. |
| `strategy/` | Mengevaluasi konteks tren, skor bukti reversal, setup, trigger, dan keputusan akhir. |
| `database/` | Menyediakan akses penyimpanan dan pengambilan data dari PostgreSQL. |
| `telegram_bot/` | Menyusun dan mengirim notifikasi sinyal serta laporan pasar ke Telegram. |
| `tests/` | Menyimpan pengujian untuk komponen dan logika aplikasi. |

Alur pemrosesan secara umum:

```text
Binance REST API / WebSocket
            |
            v
      Candle Collector
            |
            v
       PostgreSQL
            |
            v
   Technical Indicator Engine
            |
            v
  Multi-Timeframe Reversal Strategy
       1h -> 15m -> 5m
            |
            v
      BUY / SELL / HOLD
            |
            v
       Telegram Notifier
```

## Teknologi

- **Python** — bahasa pemrograman utama.
- **Binance Spot REST API dan WebSocket** — sumber data pasar.
- **PostgreSQL** — penyimpanan data.
- **Telegram Bot API** — pengiriman notifikasi.
- **pytest** — pengujian otomatis (apabila dependensi dan konfigurasi pengujian sudah dipasang).

## Persyaratan

Sebelum menjalankan aplikasi, siapkan:

- Python 3.x yang kompatibel dengan dependensi proyek.
- PostgreSQL.
- Koneksi internet yang stabil.
- Bot Telegram dan akses ke chat tujuan untuk menerima notifikasi.
- Konfigurasi koneksi database dan konfigurasi aplikasi sesuai variabel yang digunakan oleh source code proyek.

## Instalasi dan Menjalankan

Contoh langkah berikut menggunakan **Windows PowerShell**.

### 1. Clone repository

Ganti `<USERNAME>` dengan username GitHub pemilik repository.

```powershell
git clone https://github.com/<USERNAME>/crypto-signal-telegram-bot.git
cd crypto-signal-telegram-bot
```

### 2. Buat dan aktifkan virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Jika PowerShell menolak aktivasi karena execution policy, gunakan kebijakan yang sesuai dengan pengaturan keamanan komputer Anda. Jangan mengubah kebijakan sistem secara sembarangan.

### 3. Pasang dependensi

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Siapkan konfigurasi

Siapkan konfigurasi lokal untuk PostgreSQL, Telegram, dan komponen lain yang dibutuhkan aplikasi. Gunakan nama variabel yang memang dibaca oleh source code proyek.

- Buat file konfigurasi lokal berdasarkan contoh konfigurasi yang disediakan repository, apabila tersedia.
- Isi token Telegram, kredensial database, dan konfigurasi privat hanya di file lokal atau environment variable.
- Jangan memasukkan token, password, API secret, atau kredensial privat ke source code maupun repository publik.

### 5. Siapkan database

Buat database PostgreSQL, kemudian jalankan file migrasi SQL proyek secara berurutan. Pastikan seluruh tabel dan indeks yang dibutuhkan sudah terbentuk sebelum collector dijalankan.

### 6. Jalankan bot

Dari direktori utama proyek dan dengan virtual environment aktif:

```powershell
python -m collector.binance_websocket
```

Modul collector menjalankan proses sinkronisasi data awal dan kemudian menerima pembaruan pasar melalui WebSocket. Biarkan proses berjalan selama bot digunakan.

### 7. Jalankan pengujian

Apabila dependensi pengujian sudah terpasang:

```powershell
pytest -q
```

## Struktur Direktori

Struktur ringkas modul utama:

```text
crypto-signal-telegram-bot/
├── collector/
│   ├── binance_rest.py
│   ├── historical_collector.py
│   └── binance_websocket.py
├── database/
│   └── repository.py
├── indicators/
│   └── engine.py
├── services/
│   ├── indicator_service.py
│   └── signal_service.py
├── strategy/
│   ├── reversal_scoring.py
│   └── signal_engine.py
├── telegram_bot/
│   └── notifier.py
├── tests/
├── requirements.txt
└── README.md
```

Direktori atau file tambahan dapat tersedia sesuai perkembangan repository.

## Keamanan dan File yang Tidak Boleh Diunggah

Pastikan file dan data berikut tidak masuk ke Git:

- File `.env` atau file konfigurasi lokal yang berisi kredensial.
- Token Telegram, password PostgreSQL, API key/secret, dan data autentikasi lainnya.
- Folder virtual environment seperti `.venv/`.
- Cache Python seperti `__pycache__/` dan file bytecode.
- Log operasional, database lokal, dump, dan backup database.

Gunakan `.gitignore` untuk mengecualikan file-file tersebut. Sebelum melakukan `git push`, periksa kembali daftar file yang masuk staging dengan `git status`.

## Batasan dan Catatan Penggunaan

- Bot merupakan alat pemantauan dan analisis teknikal, bukan penasihat keuangan.
- BUY, SELL, dan HOLD adalah keluaran strategi berdasarkan kondisi indikator; keluaran tersebut tidak menjamin arah harga berikutnya.
- Bot tidak melakukan auto-trading dan tidak mengirim order transaksi ke Binance.
- Hasil pemantauan operasional yang stabil tidak dengan sendirinya membuktikan bahwa strategi memiliki kemampuan prediksi yang menguntungkan. Kualitas strategi perlu dievaluasi secara terpisah menggunakan data historis dan metodologi pengujian yang sesuai.
- Gunakan hasil analisis dengan pertimbangan dan manajemen risiko sendiri.

## Versi Strategi

| Komponen | Versi |
|---|---|
| Strategy | `3.0` |
| Reversal Scoring | `1.0` |
| Indicator calculation | `1.0` |

---

Dikembangkan sebagai proyek pemantauan dan analisis pasar cryptocurrency menggunakan Python.
