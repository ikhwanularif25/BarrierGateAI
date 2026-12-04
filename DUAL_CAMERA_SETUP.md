# CCTV Plant 1 dan Plant 2

Jalankan `main.py` untuk pemantauan, atau `functional_test.py` untuk pemantauan
beserta integrasi functional test yang diaktifkan. Keempat panel ditampilkan
dalam satu jendela 2x2 dan dikelompokkan per plant:

| Plant | Peran | IP |
|---|---|---|
| Plant 1 | MASUK | `192.168.6.101` |
| Plant 1 | KELUAR | `192.168.6.100` |
| Plant 2 | MASUK | `192.168.6.102` |
| Plant 2 | KELUAR | `192.168.6.103` |

Setiap plant memiliki status gate/presence sendiri. Satu worker inferensi
mengolah frame terbaru dari keempat kamera secara bergiliran; frame lama tidak
mengantre. Tambahan kamera dapat menurunkan AI FPS per kamera, jadi ukur lagi
setelah semua stream aktif.

## Akses tampilan lewat browser

Proses kamera dan inferensi tetap berjalan di Jetson. Browser hanya menerima
stream MJPEG dari hasil render dashboard. Aktifkan web UI di `.env`:

```env
WEB_UI_ENABLED=1
WEB_UI_HOST=0.0.0.0
WEB_UI_PORT=8080
WEB_UI_FPS=10
WEB_UI_JPEG_QUALITY=70
WEB_UI_WIDTH=960
```

Jalankan `./run_jetson.sh`, lalu cari IP Jetson yang dapat dijangkau dari
perangkat lain dengan `hostname -I`. Buka `http://IP_JETSON:8080/` di browser
untuk melihat dashboard tanpa login. Pastikan firewall mengizinkan TCP port
8080 hanya dari jaringan operator yang diperlukan. Web UI read-only; tombol
validasi tetap bekerja dari keyboard Jetson.

Web UI default-nya mati. Jika ingin Basic Auth, isi `WEB_UI_USERNAME` dan
`WEB_UI_PASSWORD` bersama-sama; password minimal 12 karakter. Tanpa keduanya,
siapa pun yang dapat mencapai alamat/port tersebut di jaringan bisa melihat
stream. Batasi dengan firewall ke LAN/VPN perusahaan dan jangan port-forward
ke internet. Frame JPEG di-encode pada worker terpisah, dibatasi oleh
`WEB_UI_FPS`, dan diperkecil maksimal ke `WEB_UI_WIDTH`; encoding tidak
memblokir loop tampilan/inferensi. FPS, kualitas, dan lebar JPEG dapat
diturunkan jika beban CPU atau bandwidth terlalu tinggi. Web UI tidak
memerlukan paket Python tambahan.

Jika Jetson hanya dipakai untuk inferensi dan browser menjadi satu-satunya
tampilan, set `DISPLAY_LOCAL_UI=0` untuk melewati jendela OpenCV dan
`waitKey()`. Jika tetap perlu tampilan dan tombol keyboard di monitor Jetson,
biarkan default `DISPLAY_LOCAL_UI=1`.

## Kredensial dan stream

Username, password, port, channel, dan stream dapat diatur per kamera dengan
prefix `CCTV_PLANT1_MASUK_`, `CCTV_PLANT1_KELUAR_`, `CCTV_PLANT2_MASUK_`, atau
`CCTV_PLANT2_KELUAR_`. Contoh:

```env
CCTV_PLANT2_MASUK_USERNAME=...
CCTV_PLANT2_MASUK_PASSWORD=...
CCTV_PLANT2_KELUAR_USERNAME=...
CCTV_PLANT2_KELUAR_PASSWORD=...
```

Variabel yang tidak diisi menggunakan pengaturan CCTV lama dari `.env`.
`CCTV_LEFT_*` dan `CCTV_RIGHT_*` tetap didukung untuk dua kamera Plant 1.
Jangan masukkan kredensial ke Git.

Kamera Plant 2 default-nya **nonaktif** dan tidak akan mencoba membuka RTSP
sampai kamera benar-benar terpasang. Setelah kedua kamera tersedia, aktifkan
dengan:

```env
CCTV_PLANT2_ENABLED=1
```

Untuk menonaktifkan satu kamera saja, gunakan
`CCTV_PLANT2_MASUK_ENABLED=0` atau `CCTV_PLANT2_KELUAR_ENABLED=0`.

## ROI dan integrasi portal

ROI Plant 1 menggunakan poligon yang sudah dikalibrasi. Kamera Plant 2 belum
terpasang, sehingga ROI keduanya sengaja belum diaktifkan. Saat stream Plant 2
tersedia, UI tetap menampilkan video dan kotak deteksi mentah dengan status
`ROI BELUM DISET`, tetapi deteksinya tidak dipakai untuk gate/presence dan
tidak mengirim status kosong. Kalibrasikan poligon Plant 2 di `CAMERA_ROIS`
setelah batas area pada frame kamera dikonfirmasi.

Mode normal `main.py` mengirim event Plant 1 ke endpoint Node-RED yang sudah ada.
Pengiriman Plant 2 dinonaktifkan secara default agar event Plant 2 tidak masuk
ke controller/portal Plant 1. Aktifkan hanya setelah flow/controller Plant 2
terpisah siap:

```env
NODE_RED_PLANT2_ENABLED=1
NODE_RED_PLANT2_URL=http://<host-plant2>:<port>/barrier-gate/detection
```

Plant 2 memerlukan URL tersendiri; aplikasi menolak konfigurasi aktif tanpa
URL. Payloadnya memakai identitas kamera `CAMxxx_P2_MASUK` atau
`CAMxxx_P2_KELUAR` dan menyertakan `plant=plant2`. Sesuaikan flow Plant 2 agar
mengenali identitas tersebut sebelum mengaktifkan pengiriman.

## Kontrol UI dan verifikasi

- `1` / `2`: validasi simulasi kamera MASUK / KELUAR Plant 1.
- `3` / `4`: validasi simulasi kamera MASUK / KELUAR Plant 2; tidak aktif
  sebelum ROI kamera tersebut dikonfigurasi.
- `R`: reset validasi; `F`: fullscreen; `Q` / `Esc`: keluar.

Validasi UI hanya mengubah tampilan dan tidak mengirim perintah portal. Uji
koneksi RTSP, ROI, AI FPS, dan integrasi Node-RED di lokasi setelah kamera
Plant 2 dipasang.
