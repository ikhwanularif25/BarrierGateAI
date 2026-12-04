# Perbaikan satu portal, dua kamera

## Python

`dual_camera.py` sekarang menggunakan `SharedGateEvents`, bukan hanya `RightCameraEvents`.

- Deteksi kendaraan tanpa muatan dari MASUK atau KELUAR dapat dikirim ke Node-RED.
- Masing-masing kamera menggunakan ROI-nya sendiri. Confidence tidak diturunkan.
- Presence merupakan gabungan kedua sisi: kendaraan di salah satu sisi berarti `has_vehicle=true`. `false` hanya dikirim bila kedua kamera memiliki hasil AI baru dan kedua ROI tidak berisi kendaraan.
- Data kamera terputus/kedaluwarsa bukan bukti area kosong. Pembukaan otomatis untuk EMPTY ditahan bila salah satu sisi belum diketahui.
- Jika ada bukti kendaraan bermuatan di ROI sisi mana pun, status EMPTY dari sisi lain ditahan. Jalur LOADED tetap membutuhkan validasi Odoo pada controller.
- Payload MASUK: `camera=CAMxxx_IN`, `zone=IN`, `camera_side=left`, `camera_ip=192.168.6.101`. KELUAR mempertahankan identitas `CAMxxx`, `zone=OUT` dan menambahkan side/IP. xxx mengikuti CAMERA_NUMBER yang sudah digunakan aplikasi.
- Presence tetap memakai satu identitas portal CAMxxx sehingga cocok dengan controller satu sesi pada flow yang diberikan.
- Log `[SHARED GATE]` menjelaskan keputusan. Log `[NODE-RED] sent` tetap merupakan laporan pengiriman HTTP.

## Node-RED

1. Buka Function **Gate Controler**, ID `ec4a6148d6e86de4`, pada flow **Gate RM Plant 1**.
2. Cadangkan isi Function yang sekarang.
3. Ganti isinya dengan seluruh isi `node_red_gate_controller.js`. Tetap gunakan **2 outputs** dan sambungan yang sudah ada.
4. Deploy pada saat operasional portal memungkinkan. Hanya satu HTTP In aktif untuk `POST /barrier-gate/detection` pada server tersebut.
5. Tutup aplikasi AI lama lalu jalankan ulang `python main.py`. Mode dual-camera
normal sekarang menginisialisasi Node-RED events; `functional_test.py` tidak
diperlukan untuk pengiriman production.

Perubahan logika controller hanya pada syarat memulai ulang timer EMPTY: pergantian `forklift_empty` ke `troli_empty` tidak mengulang timer. Waktu tunggu 3 detik untuk EMPTY dan 3 detik area tanpa kendaraan untuk CLOSE. LOADED, batas kesegaran laporan, validasi Odoo, topic MQTT, dan larangan OPEN berulang tetap mengikuti Function yang diberikan pengguna.

Perubahan Python belum aktif pada proses yang sudah berjalan sampai aplikasi dimulai ulang. Perubahan controller perlu diterapkan di editor Node-RED; file ini tidak melakukan deploy ke server.

## Pemeriksaan

`test_shared_gate.py` menguji dua sisi, ROI, presence gabungan, prioritas muatan, kamera putus, hasil kedaluwarsa, batas confidence, dan pembatasan pengiriman. `test_gate_controller.cjs` menguji timer, pergantian label EMPTY, validasi LOADED, CLOSE dan pengiriman satu OPEN per sesi.

Uji gabungan memakai pesan Python simulasi melalui Function Validate Detection dari export asli lalu controller: MASUK EMPTY dan KELUAR tanpa kendaraan menghasilkan satu OPEN simulasi pada detik ke-3. Tidak ada HTTP POST, MQTT publish, atau perintah ke portal fisik dalam pengujian.
