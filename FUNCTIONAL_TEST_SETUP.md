# Functional Test dan Node-RED

## Functional test

`functional_test.py` mengirim event deteksi ke endpoint Node-RED yang dikonfigurasi
di `.env`. Snapshot test hanya disimpan lokal di `functional_test_snapshots/`;
gambar tidak diunggah ke layanan eksternal.

Untuk menjalankan functional test:

```bash
python functional_test.py
```

Keluar dengan `Q` atau `ESC`. `FUNCTION_TEST_COOLDOWN=10` membatasi snapshot
class/zone yang sama menjadi satu setiap 10 detik.

## Node-RED di aplikasi production

Mode dual-camera normal (`python main.py`) juga mengirim presence dan deteksi
qualified ke Node-RED. Pengiriman berjalan pada worker thread tersendiri, jadi
request HTTP tidak menahan inference. Untuk Plant 1, konfigurasi default endpoint
tetap `http://192.168.5.2:1880/barrier-gate/detection`.

Atur endpoint atau nonaktifkan integrasi melalui `.env`:

```env
NODE_RED_ENABLED=1
NODE_RED_URL=http://192.168.5.2:1880/barrier-gate/detection
NODE_RED_TIMEOUT=3
```

Plant 2 tetap nonaktif sampai endpoint dan ROI kameranya disiapkan:

```env
NODE_RED_PLANT2_ENABLED=0
NODE_RED_PLANT2_URL=
```

Restart aplikasi setelah mengubah konfigurasi.

## Payload dan flow Node-RED

Python mengirim POST JSON ke endpoint yang sama:

- Presence: `event=vehicle_presence`, `camera`, `has_vehicle`, `observed_at`.
- Deteksi: `class_name`, `inside_roi`, `confidence`, dan metadata kamera/plant.

Node-RED HTTP In menerima object tersebut di `msg.payload`. Sebelum mengirimnya
ke Function controller dalam `node_red_gate_controller.js`, adapter flow harus
memetakan:

- `event=vehicle_presence` menjadi `msg.gateEvent="presence"` dan pertahankan
  object payload di `msg.payload`.
- Payload deteksi menjadi `msg.barrier_detection=msg.payload`.

Pastikan Function controller masih menerima event Odoo (`odoo_update`) melalui
jalur flow yang sudah ada. Instruksi integrasi controller bersama ada di
[`NODE_RED_SHARED_GATE.md`](./NODE_RED_SHARED_GATE.md).
