# Link Bio — A. Habiburrahman

Halaman profil ala Linktree mandiri dengan desain *frosted glass* monokrom (putih – abu perak – hitam arang), form edit mandiri lewat **Pages CMS**, dan penarikan artikel otomatis dari **NU Online** maupun blog/situs ber-RSS.

## Struktur File

- `index.html` — Halaman utama (HTML + CSS + JS) yang otomatis memuat `config.json` dan `articles.json`.
  - **Layar pertama pas 1 layar HP (`390 × 760`):** Foto profil *squircle* → Nama → Bio → 4 ikon medsos → Banner utama 3 artikel terbaru → Running text **Produk Pilihan**.
  - **Karosel "Populer":** 5 kartu kotak `1:1` berisi artikel terpopuler pilihan (dari `config.json`) atau otomatis dilengkapi dari `articles.json`.
  - **Daftar "Favorit":** 5 artikel acak dari seluruh pool `articles.json` dengan tombol **Acak**.
- `admin.html` — Shortcut ringan menuju halaman edit mandiri (`https://app.pagescms.org`).
- `.pages.yml` — Konfigurasi form edit mandiri Pages CMS (tanpa pemilik perlu menyentuh kode HTML/JSON).
- `config.json` — Data profil, link author (`authorLinks`), produk pilihan (`affiliateProducts`), media sosial (`socials`), dan artikel populer (`popularArticles`).
- `articles.json` — Database artikel hasil tarikan otomatis oleh GitHub Actions.
- `assets/favicon.svg` — Ikon tab browser (dan folder tempat foto profil yang diunggah via Pages CMS disimpan).
- `scripts/fetch_articles.py` — Skrip Python 3 standar (tanpa `pip install`) yang membaca `authorLinks` dari `config.json`.
  - Mendukung semua portal jaringan **NU Online** (`nu.or.id`, `jatim.nu.or.id`, `jabar.nu.or.id`, dll.).
  - Mendukung **auto-deteksi RSS/Atom feed** untuk blog atau media lain (WordPress, Blogspot, Medium, Substack, Ghost, dll.).
- `.github/workflows/update-articles.yml` — Robot GitHub Actions yang otomatis berjalan:
  1. **Setiap 6 jam** (`0 */6 * * *`) untuk mengecek tulisan baru.
  2. **Langsung saat `config.json` disimpan** (misal setelah pemilik menambah/mengganti `authorLinks` di Pages CMS).
  3. **Manual** lewat tombol *Run workflow* di tab Actions.

## Cara Upload & Online-kan di GitHub

1. **Buat repository baru** di GitHub (misal `usernamekamu.github.io` agar URL pendek, atau `link-bio`). Pilih **Public**.
2. **Upload semua file & folder** di dalam `LINK BIO` (termasuk file/folder tersembunyi `.github` dan `.pages.yml`).
   - *Tips macOS:* tekan `Cmd + Shift + .` (titik) di Finder untuk menampilkan file tersembunyi saat upload lewat browser, atau push via `git`.
3. **Aktifkan GitHub Pages:**
   - Buka **Settings → Pages**.
   - Pada *Source*, pilih **Deploy from a branch**.
   - Pilih branch **`main`** dan folder **`/ (root)`**, lalu klik **Save**.
4. **Aktifkan izin auto-update GitHub Actions:**
   - Buka **Settings → Actions → General**.
   - Pada *Workflow permissions*, pilih **Read and write permissions**, lalu klik **Save**.
   - Buka tab **Actions → Update Artikel Otomatis → Run workflow** untuk menguji tarikan otomatis pertama kali.

## Cara Mengaktifkan Form Edit Mandiri (Pages CMS)

1. Buka [https://app.pagescms.org](https://app.pagescms.org) dan login menggunakan **akun GitHub kamu**.
2. Pilih repository yang baru dibuat — Pages CMS otomatis membaca `.pages.yml` dan menampilkan menu **Pengaturan Bio**.
3. Untuk mengundang pemilik halaman (tanpa perlu bikin akun GitHub):
   - Buka menu **Collaborators → Invite collaborator**.
   - Masukkan **alamat email pemilik** (dia akan mendapat *magic link* lewat email untuk langsung login ke form).
4. Setiap kali pemilik mengubah bio, upload foto, mengganti **Produk Pilihan**, atau menempel **Link Author**, lalu klik **Save**:
   - File `config.json` otomatis tersimpan di GitHub.
   - Halaman bio otomatis diperbarui (~30–60 detik).
   - Jika `authorLinks` berubah, GitHub Actions otomatis langsung menarik artikel terbaru!

## Menjalankan Skrip Secara Lokal

```bash
python3 scripts/fetch_articles.py
python3 -m http.server 8765
```

Lalu buka `http://localhost:8765` di browser.
