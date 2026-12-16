# Hasil Evaluasi

Data uji: 18 anomali buatan pada 3 rak selama 7 hari.

## Ringkasan

| Metode | Terdeteksi | Recall | Alarm palsu/hari | Rata-rata waktu deteksi |
|---|---|---|---|---|
| A. Threshold saja (aturan) | 6/18 | 33% | 0.0 | 16.3 menit |
| B. Z-score saja | 15/18 | 83% | 0.0 | 6.4 menit |
| C. Isolation Forest saja | 13/18 | 72% | 0.0 | 9.2 menit |
| D. Hybrid (aturan + z-score + IF) | 18/18 | 100% | 0.0 | 6.3 menit |

## Per jenis anomali

Format: terdeteksi/total (rata-rata menit sampai alert muncul)

| Jenis anomali | A. Threshold saja (aturan) | B. Z-score saja | C. Isolation Forest saja | D. Hybrid (aturan + z-score + IF) |
|---|---|---|---|---|
| aliran_udara_ringan | 0/3 | 3/3 (14 mnt) | 3/3 (21 mnt) | 3/3 (12 mnt) |
| aliran_udara_terhambat | 0/3 | 3/3 (7 mnt) | 3/3 (9 mnt) | 3/3 (7 mnt) |
| lonjakan_beban | 0/3 | 3/3 (2 mnt) | 3/3 (2 mnt) | 3/3 (2 mnt) |
| pendinginan_gagal | 3/3 (25 mnt) | 3/3 (7 mnt) | 1/3 (15 mnt) | 3/3 (7 mnt) |
| sensor_macet | 3/3 (8 mnt) | 0/3 | 0/3 | 3/3 (8 mnt) |
| server_mati | 0/3 | 3/3 (2 mnt) | 3/3 (2 mnt) | 3/3 (2 mnt) |
