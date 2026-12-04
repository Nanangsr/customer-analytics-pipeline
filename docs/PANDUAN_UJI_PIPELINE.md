# Panduan menguji pipeline dan mengatur rentang data

Panduan ini untuk menjalankan pipeline proyek ini sendiri, tanpa menulis kode. Semua langkah utama cukup diklik di GitHub.

## 1. Apa yang terjadi setiap kali pipeline dijalankan

Data Online Retail II berisi transaksi 1 Des 2009 sampai 9 Des 2011. Pipeline memasukkannya **bertahap**, seolah data baru datang:

1. Batch pertama selalu berisi **tahun pertama** (1 Des 2009 s.d. 9 Des 2010).
2. Setiap run berikutnya menambah beberapa hari setelahnya (bawaannya 7 hari).
3. Setelah data baru masuk, dbt membangun ulang semua tabel dan menjalankan **64 tes data dan 3 unit test**. Kalau satu tes gagal, run berhenti dan dashboard tidak diperbarui.
4. Model menghitung nilai pelanggan dan peluang membeli lagi, lalu hasilnya disimpan ke repo. Dashboard dan dokumentasi dbt ikut diperbarui.

Sampai mana data sudah dimasukkan dicatat di file `state/replay_state.json`. Kamu tidak perlu mengubah file itu sendiri.

## 2. Persiapan (sekali saja)

Di halaman repo GitHub:

1. **Settings → Actions → General → Workflow permissions** → pilih **Read and write permissions** → **Save**.
   Tanpa ini, run gagal di langkah "Commit replay state and dashboard data".
2. **Settings → Pages → Build and deployment → Source** → pilih **GitHub Actions**.
   Tanpa ini, dokumentasi dbt tidak terbit (run tetap hijau, langkah Pages dilewati).

## 3. Menjalankan pipeline dari GitHub

1. Buka tab **Actions** di repo.
2. Di kiri, klik **Pipeline run**.
3. Di kanan, klik tombol **Run workflow**.
4. Isi pilihan (lihat tabel di bawah), lalu klik tombol hijau **Run workflow**.
5. Tunggu sampai muncul centang hijau. Biasanya 3–5 menit. Mode `sampai-tanggal` bisa lebih lama, sekitar 10 detik untuk setiap 7 hari data.

### Pilihan mode

| Mode | Kegunaan | Isian yang dipakai |
| --- | --- | --- |
| `tambah-hari` | Menambah data beberapa hari berikutnya. Ini mode sehari-hari. | **days**: jumlah hari, 1–400 |
| `sampai-tanggal` | Mengatur **rentang data** langsung sampai tanggal tertentu. | **until**: tanggal akhir, format `YYYY-MM-DD` |
| `mulai-ulang` | Mengulang dari awal. Hanya tahun pertama yang dimuat. | tidak ada |
| `uji-saja` | Menjalankan ulang semua tes tanpa menambah data. Cocok untuk mengecek pipeline masih sehat. | tidak ada |

Isian yang tidak dipakai oleh mode yang dipilih boleh dibiarkan.

### Aturan rentang tanggal

| Hal | Nilai |
| --- | --- |
| Tanggal paling awal data | 2009-12-01 |
| Akhir batch pertama (selalu dimuat dulu) | 2010-12-09 |
| Tanggal terakhir yang bisa dipilih | 2011-12-09 |
| Format tanggal | `2011-06-30` (tahun-bulan-tanggal) |

- `sampai-tanggal` dengan tanggal **lebih awal** dari data yang sudah dimuat akan **mengulang dari awal**, lalu memuat sampai tanggal itu. Jadi kamu bisa mundur ke tanggal mana pun.
- Tanggal sebelum 2010-12-10 tetap memuat tahun pertama penuh, karena batch pertama selalu satu tahun.
- `tambah-hari` saat data sudah sampai 2011-12-09 akan memulai siklus baru dan hanya memuat tahun pertama. Jalankan lagi untuk menambah hari.

## 4. Membaca hasil

- **Ringkasan run.** Klik run yang selesai. Di bagian bawah ada tabel **Hasil pipeline run**: data sampai tanggal berapa, jumlah batch, jumlah tes lulus dan gagal, jumlah pelanggan, dan pelanggan yang pindah negara.
- **Centang hijau** berarti semua tes lulus dan data baru sudah disimpan. **Silang merah** berarti ada yang gagal: klik langkah yang merah untuk melihat pesannya.
- **Dashboard Streamlit** membaca file di `app/data/`. Setelah run hijau, Streamlit Cloud memperbarui otomatis dalam beberapa menit. Kalau belum berubah, buka menu ⋮ → **Reboot app**.
- **Dokumentasi dbt** (kalau Pages sudah aktif): `https://nanangsr.github.io/customer-analytics-pipeline/`. Klik tombol lingkaran di kanan bawah untuk melihat diagram lineage.

## 5. Skenario latihan

**A. Cek pipeline sehat.** Mode `uji-saja`. Harapannya: hijau, 64 tes data dan 3 unit test lulus.

**B. Lihat data bertambah bertahap.**
1. Mode `mulai-ulang` → data sampai 2010-12-09.
2. Mode `tambah-hari`, days `30` → data sampai 2011-01-08.
3. Bandingkan angka pelanggan dan pesanan di ringkasan kedua run.

**C. Atur rentang langsung.** Mode `sampai-tanggal`, until `2011-06-30`. Lalu buka tab **Model check** di dashboard. Uji model memakai 183 hari terakhir dari data yang dimuat, jadi hasilnya berbeda dari README yang memakai data penuh sampai 2011-12-09.

**D. Kembalikan ke data penuh.** Mode `sampai-tanggal`, until `2011-12-09`. Angka di dashboard kembali sama dengan README.

**E. Lihat pipeline menolak data rusak.** Tab **Actions → CI → Run workflow**. Salah satu tesnya sengaja memasukkan batch yang sama dua kali dan memastikan dbt berhenti di tes `source_unique_landing_invoice_lines_source_row`. Run CI ini tidak mengubah data di repo.

## 6. Menjalankan di laptop (opsional)

Butuh Python 3.13 dan Git. Di Windows, pakai Command Prompt atau Git Bash:

```bash
git clone https://github.com/Nanangsr/customer-analytics-pipeline
cd customer-analytics-pipeline
python -m venv .venv
.venv\Scripts\activate          # Git Bash / Mac / Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m pipeline.manual_run --mode uji-saja
python -m pipeline.manual_run --mode tambah-hari --days 30
python -m pipeline.manual_run --mode sampai-tanggal --until 2011-06-30
python -m pipeline.manual_run --mode mulai-ulang
python -m pytest                       # termasuk tes batch ganda
streamlit run app/streamlit_app.py     # dashboard di http://localhost:8501
```

Run pertama di laptop mengunduh data dari UCI (43,5 MB) dan butuh 1–2 menit untuk membacanya. Perubahan di laptop tidak masuk ke GitHub kecuali kamu commit dan push sendiri.

## 7. Masalah umum

| Gejala | Penyebab dan solusi |
| --- | --- |
| Gagal di "Commit replay state and dashboard data" dengan pesan `403` atau `Permission denied` | Workflow permissions belum *Read and write*. Lihat bagian 2. |
| Langkah Pages kuning/merah, tapi run lain hijau | Pages belum diatur ke *GitHub Actions*. Lihat bagian 2. |
| `'until' must be a date like 2011-06-30` | Format tanggal salah. Pakai tahun-bulan-tanggal, misalnya `2011-06-30`. |
| `'until' must be between ...` atau `'days' must be between 1 and 400` | Isian di luar rentang. Lihat aturan rentang tanggal. |
| `Nothing is loaded yet` | Mode `uji-saja` dijalankan sebelum ada data. Jalankan `mulai-ulang` dulu. |
| Gagal di langkah dbt dengan tulisan `FAIL` | Ada tes kualitas data yang gagal. Buka log langkah itu dan cari baris `FAIL` untuk nama tesnya. Data di repo tidak berubah. |
| Tombol Run workflow tidak muncul | Pastikan sudah login dan membuka workflow **Pipeline run** di tab Actions. |

## 8. Biaya

Repo ini publik, jadi GitHub Actions, GitHub Pages, dan Streamlit Community Cloud gratis. Pipeline hanya berjalan saat kamu menekan **Run workflow**, jadi tidak ada yang berjalan diam-diam.
