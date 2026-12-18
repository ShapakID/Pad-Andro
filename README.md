# Phone Stick 🦊

HP jadi stik game buat laptop, sambung lewat WiFi yang sama. HP tidak perlu
install aplikasi: cukup scan QR dari laptop, halaman stik langsung kebuka
di browser HP. Di laptop, input HP diubah jadi gamepad virtual Xbox 360,
jadi game mengenalinya seperti stik asli yang nyolok.

Layout di HP bisa diganti kapan saja tanpa putus koneksi, pilihanmu
tersimpan di HP:

- **PlayStation** — simbol △ ○ ✕ □, L1/L2/R1/R2, analog sejajar, SHARE/OPTIONS.
- **Xbox** — ABXY berwarna, LB/LT/RB/RT, analog offset khas Xbox.
- **Fighting** — D-pad besar di kiri, grid 8 tombol sejajar di kanan
  ala Tekken (1 2 L1 R1 / 3 4 L2 R2), tanpa analog yang mengganggu.

Tampilan bisa diatur sendiri ala PPSSPP: tekan **✎ Atur** di bar atas,
seret tombol/D-pad/analog buat pindah posisi, cubit dua jari atau pakai
slider buat mengubah ukuran dan transparansi per tombol. Hasilnya
tersimpan di HP per layout; **Reset layout** mengembalikan bawaan.

## Android-nya gimana?

Ada dua cara, stiknya sama:

**Pakai APK Pad Andro (disarankan).** Install `PadAndro.apk` di HP:
buka file-nya, kalau Android bertanya, izinkan **install dari sumber
ini** buat aplikasi yang kamu pakai membuka file itu (file manager
atau WhatsApp). Itu wajar buat APK di luar Play Store. APK ini
ditandatangani kunci debug (debug-signed), jadi memang buat dipakai
sendiri, bukan rilis Play Store. Buka aplikasinya, tekan **Scan QR**,
izinkan kamera, arahkan ke QR di terminal laptop. Halaman stik
langsung kebuka full-screen landscape dan layar tidak mati selama
main. Tombol Back kembali ke layar awal. Alamat terakhir diingat buat
sambung ulang cepat, tapi token berubah tiap penerima di laptop
dijalankan ulang, jadi kalau sambung ulang gagal, scan QR yang baru.
Tidak mau scan juga bisa: tempel alamatnya manual di layar awal.

**Tanpa install apa pun.** Scan QR dari terminal laptop pakai kamera,
halaman stik kebuka di Chrome HP, putar landscape, tekan ⛶.

Source APK ada di folder `android/`, dibangun tanpa Gradle
(`android/build.sh`, butuh JDK 17 + Android SDK). Bluetooth belum
ada; WiFi dulu.

## Cara jalan di Windows

Syarat: HP dan laptop di WiFi yang sama.

Cara paling gampang, satu kali klik: dobel-klik **`MULAI-STIK.bat`**.
File itu memasang Python lewat winget kalau belum ada, memasang
`vgamepad` + `qrcode`, lalu menyalakan penerima sendiri. Yang mungkin
tetap butuh klikmu: izin administrator buat driver ViGEmBus dan izin
Windows Firewall di jaringan Private.

Cara manual:

```powershell
cd phone-stick
pip install vgamepad qrcode
python server.py
```

Terminal akan menampilkan mode yang aktif, alamat, dan QR code. Scan QR
itu pakai kamera HP, putar HP ke landscape, tekan tombol ⛶ buat layar
penuh, lalu main. Berhenti dengan Ctrl+C di terminal laptop.

Catatan soal driver: gamepad virtual butuh driver **ViGEmBus**.
`pip install vgamepad` di Windows menjalankan installer ViGEmBus yang
dibundel library itu, jadi kamu akan diminta izin administrator saat
install. Kalau lebih suka pasang drivernya sendiri, ambil installer resmi
dari repo GitHub **nefarius/ViGEmBus** bagian Releases (jangan dari situs
driver pihak ketiga), jalankan sebagai administrator, lalu restart bila
diminta. Tanpa driver, penerima otomatis turun ke mode keyboard cadangan
dan bilang terus terang di terminal serta di halaman HP.

Pilihan mode manual:

```powershell
python server.py --mode gamepad    # paksa gamepad virtual
python server.py --mode keyboard   # paksa keyboard cadangan
python server.py --mode sim        # cuma log input di terminal, buat nyoba
python server.py --port 9000       # ganti port (default 8765)
```

Kalau Windows Firewall bertanya, izinkan Python di jaringan **Private**
saja. Jangan buka port ini ke internet; stik ini memang cuma buat jaringan
lokal, dan URL-nya memakai token acak tiap penerima dijalankan supaya
orang lain di WiFi yang sama tidak asal menyambung. Satu HP aktif dalam
satu waktu; HP kedua ditolak dengan pesan jelas.

## Pemetaan tombol

Semua layout diterjemahkan ke gamepad Xbox 360 yang sama:

| PlayStation | Xbox | Fighting | Gamepad virtual | Keyboard cadangan |
|---|---|---|---|---|
| ✕ | A | 3 | A | J |
| ○ | B | 4 | B | K |
| □ | X | 1 | X | U |
| △ | Y | 2 | Y | I |
| L1 | LB | L1 | Left Bumper | Q |
| R1 | RB | R1 | Right Bumper | E |
| L2 | LT | L2 | Left Trigger | 1 |
| R2 | RT | R2 | Right Trigger | 3 |
| SHARE | Back | SELECT | Back | Tab |
| OPTIONS | Start | START | Start | Enter |
| L3 (ketuk analog kiri) | LS | — | Left Thumb | Shift |
| R3 (ketuk analog kanan) | RS | — | Right Thumb | Ctrl |
| D-pad | D-pad | D-pad | D-pad | Tombol panah |
| Analog kiri | Analog kiri | — | Left stick | W A S D |
| Analog kanan | Analog kanan | — | Right stick | T F G H |

Di layout Fighting, tombol 1/2/3/4 setara □/△/✕/○. Mode keyboard
cadangan hanya berguna buat game yang menerima keyboard; game yang hanya
mau gamepad butuh mode gamepad virtual.

## Yang sudah dan belum terbukti

Sudah dites otomatis di Linux dalam mode simulasi (`python -m unittest
discover -s tests -v`, 13 tes): halaman stik tampil, token salah ditolak,
HP kedua ditolak, pemetaan ketiga layout benar termasuk D-pad diagonal
dan analog, ganti layout tanpa putus koneksi dan input direset supaya
tidak ada tombol nyangkut, ping/pong buat indikator latensi, dan pemetaan
keyboard cadangan, penanda versi UI sama dengan versi APK, dan mode
atur custom UI (posisi/ukuran/transparansi tersimpan per layout).

Catatan install APK: aplikasi ini ditandatangani kunci debug dan belum
terdaftar sebagai developer terverifikasi, jadi toko bawaan tertentu
(misalnya V-Appstore di vivo) bisa menolaknya. Kalau kena, install
langsung dari Chrome lewat Penginstal Paket, lewat ADB dari laptop, atau
pakai halaman stik dari QR tanpa APK.

Belum terbukti sebelum dicoba di laptop Windows dan HP beneran:
gamepad virtual dikenali game, rasa analog dan multi-touch di layar HP,
getaran, dan latensi asli lewat WiFi rumah/kos. Bluetooth belum ada di
versi ini; WiFi dulu, Bluetooth menyusul kalau memang perlu.

## Isi folder

- `MULAI-STIK.bat` — dobel-klik di Windows: pasang dependensi, lalu jalan.
- `server.py` — penerima di laptop (Python standard library; `vgamepad`
  dan `qrcode` opsional).
- `stick.html` — halaman stik yang dibuka HP.
- `tests/test_phone_stick.py` — tes otomatis mode simulasi.
- `PadAndro.apk` — aplikasi Android-nya (debug-signed).
- `android/` — source APK dan `build.sh`-nya.
