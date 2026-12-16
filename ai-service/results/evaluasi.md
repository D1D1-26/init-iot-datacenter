# Hasil Evaluasi (data simulasi)

180 kejadian gangguan dan 3 x 24 jam data normal. Data uji memakai seed acak yang berbeda dari data latih, tetapi berasal dari simulator yang sama. Angka ini menunjukkan sistem bekerja sesuai rancangan, bukan akurasi di lapangan.

| Metode | Terdeteksi | Diagnosis benar | Rata-rata waktu | Alarm palsu per node per hari |
|---|---|---|---|---|
| Guardrail saja | 86/180 | 86/180 (48%) | 19 detik | 0.0 |
| Guardrail + z-score | 180/180 | 180/180 (100%) | 19 detik | 0.0 |
| Guardrail + Isolation Forest | 138/180 | 137/180 (76%) | 25 detik | 0.0 |
| Hybrid lengkap | 180/180 | 180/180 (100%) | 19 detik | 0.0 |

## Diagnosis benar per jenis gangguan (rata-rata detik)

| Gangguan | Guardrail saja | Guardrail + z-score | Guardrail + Isolation Forest | Hybrid lengkap |
|---|---|---|---|---|
| Listrik padam | 15/15 (0 dtk) | 15/15 (0 dtk) | 15/15 (0 dtk) | 15/15 (0 dtk) |
| Tegangan turun (190 V) | 15/15 (0 dtk) | 15/15 (0 dtk) | 15/15 (0 dtk) | 15/15 (0 dtk) |
| Tegangan lebih (248 V) | 15/15 (0 dtk) | 15/15 (0 dtk) | 15/15 (0 dtk) | 15/15 (0 dtk) |
| Tegangan turun halus (209 V) | 0/15 | 15/15 (9 dtk) | 0/15 | 15/15 (9 dtk) |
| Pendingin gagal | 15/15 (18 dtk) | 15/15 (15 dtk) | 15/15 (18 dtk) | 15/15 (15 dtk) |
| Pendingin melemah (halus) | 11/15 (45 dtk) | 15/15 (32 dtk) | 11/15 (45 dtk) | 15/15 (32 dtk) |
| Aliran udara terhambat | 0/15 | 15/15 (17 dtk) | 5/15 (119 dtk) | 15/15 (17 dtk) |
| Aliran udara terhambat halus (+12%) | 0/15 | 15/15 (70 dtk) | 1/15 (261 dtk) | 15/15 (70 dtk) |
| Server mati | 0/15 | 15/15 (9 dtk) | 15/15 (11 dtk) | 15/15 (9 dtk) |
| Sebagian server mati (-35%) | 0/15 | 15/15 (9 dtk) | 15/15 (32 dtk) | 15/15 (9 dtk) |
| Lonjakan beban | 0/15 | 15/15 (9 dtk) | 15/15 (20 dtk) | 15/15 (9 dtk) |
| Sensor macet | 15/15 (57 dtk) | 15/15 (57 dtk) | 15/15 (57 dtk) | 15/15 (57 dtk) |
