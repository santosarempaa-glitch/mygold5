# myGold5

Dasbor harga emas Indonesia untuk ponsel dan tablet.

- **Pegadaian**: harga beli dan jual kembali Tabungan Emas, riwayat 360 hari, serta emas batangan Antam, UBS, Galeri 24 dan merek lain.
- **Currency API** (paket terbuka `@fawazahmed0/currency-api`): emas dunia (harga spot) dan kurs USD/IDR, terbit sekali sehari, dihitung ke rupiah per gram.
- Grafik 1 minggu, 1 bulan, 3 bulan, 1 tahun, 5 tahun.
- Perkiraan 7 hari ke depan dengan rentang keyakinan 80% dan hasil uji ketepatannya.
- Kalkulator gram ke rupiah.

## Cara kerja

| Berkas | Fungsi |
| --- | --- |
| `index.html` | Halaman aplikasi. Membaca `data.js`, lalu mengecek data baru tiap 5 menit. |
| `ambil-harga.py` | Mengambil harga dari pegadaian.co.id dan Currency API, menulis `data.js`. Hanya pustaka bawaan Python. |
| `.github/workflows/perbarui-harga.yml` | Robot GitHub Actions: menjalankan skrip dan menerbitkan hasilnya ke GitHub Pages, lalu memesan jalan berikutnya 30 menit kemudian. Jadwal cron hanya cadangan. |
| `riwayat-dunia.json` | Riwayat awal emas dunia dari Google Finance sampai 15 Desember 2026. Hari berikutnya disambung otomatis dan tersimpan di `data.js`. |
| `manifest.webmanifest`, `ikon-192.png`, `ikon-512.png` | Agar bisa dipasang di layar utama ponsel seperti aplikasi. |

Bila Pegadaian gagal dibaca, robot berhenti tanpa menerbitkan, sehingga halaman tetap memakai data terakhir yang benar. Bila hanya emas dunia yang gagal, bagian emas dunia disembunyikan dan harga Pegadaian tetap tampil.

## Memasang di GitHub (sekali saja)

1. Buat repositori **publik** bernama `mygold5` di akun GitHub Anda, lalu unggah seluruh isi folder ini ke cabang `main`.
2. Buka **Settings → Pages**, pada **Source** pilih **GitHub Actions**.
3. Buka tab **Actions**, pilih **Perbarui harga emas**, klik **Run workflow** untuk terbitan pertama.
4. Aplikasi tampil di `https://NAMA-AKUN.github.io/mygold5/`. Di ponsel, buka alamat itu lalu pilih **Tambahkan ke layar utama**.

## Menjalankan sendiri

```bash
python3 ambil-harga.py        # menulis data.js di folder ini
python3 -m http.server 8000   # lalu buka http://localhost:8000
```

## Catatan

Penjadwal GitHub sering menunda atau melewatkan jadwal, jadi robot memesan sendiri jalan berikutnya. Agar penantian 30 menit itu tidak memakai mesin, buka **Settings → Environments → jeda**, centang **Wait timer**, isi `25` menit, lalu simpan. Angka dapat berbeda dari harga transaksi di gerai. myGold5 adalah alat pantau pribadi, tidak berafiliasi dengan Pegadaian maupun penyedia data lain, dan bukan saran investasi.
