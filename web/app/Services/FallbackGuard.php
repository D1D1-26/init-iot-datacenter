<?php

namespace App\Services;

use App\Models\Node;

/**
 * Penjaga cadangan saat layanan AI mati: hanya memeriksa batas pasti milik node.
 * Hasilnya diberi lapis "cadangan server", jadi tidak pernah tampak seperti penilaian AI.
 */
class FallbackGuard
{
    public const LAYER = 'cadangan server (AI mati)';

    public static function isBlackout(array $r): bool
    {
        return $r['sensor_status'] === 'NO_RESPONSE' || ($r['ac_voltage_rms'] !== null && $r['ac_voltage_rms'] < 10);
    }

    public function evaluate(Node $node, array $r): array
    {
        $lim = $node->limits();
        $found = [];
        $add = function (string $family, string $label, string $severity, string $reason, string $cause, string $advice) use (&$found) {
            $found[$family] ??= compact('label', 'family', 'severity') + [
                'layer' => self::LAYER, 'reasons' => [$reason], 'root_cause' => $cause, 'recommendation' => $advice,
            ];
        };
        [$v, $w, $t, $h] = [$r['ac_voltage_rms'], $r['active_power_w'], $r['temp_inlet_c'], $r['humidity_inlet_rh']];

        if (self::isBlackout($r)) {
            $add('power', 'POWER_BLACKOUT_PRE_UPS', 'CRITICAL', 'Tegangan sebelum UPS 0 V', 'Listrik', 'Pastikan UPS/genset aktif, lalu cek MCB dan panel.');
        } elseif ($v !== null && $v < $lim['volt_min']) {
            $add('power', 'VOLTAGE_SAG', $v < $lim['volt_min'] - 25 ? 'CRITICAL' : 'WARNING',
                sprintf('Tegangan %.1f V di bawah batas %g V', $v, $lim['volt_min']), 'Listrik', 'Cek beban besar yang baru menyala dan stabilizer.');
        } elseif ($v !== null && $v > $lim['volt_max']) {
            $add('power', 'OVERVOLTAGE', $v > $lim['volt_max'] + 15 ? 'CRITICAL' : 'WARNING',
                sprintf('Tegangan %.1f V di atas batas %g V', $v, $lim['volt_max']), 'Listrik', 'Cek stabilizer dan sambungan netral.');
        }
        if ($t !== null && $t > $lim['temp_limit_c']) {
            $add('thermal', 'THERMAL_ANOMALY_RISK', 'CRITICAL',
                sprintf('Suhu inlet %.1f °C melebihi batas %g °C', $t, $lim['temp_limit_c']), 'Termal', 'Cek AC/PAC ruangan dan siapkan pendingin cadangan.');
        }
        if ($h !== null && ($h > $lim['humidity_max'] || $h < $lim['humidity_min'])) {
            $high = $h > $lim['humidity_max'];
            $add('humidity', $high ? 'HUMIDITY_HIGH' : 'HUMIDITY_LOW', 'WARNING',
                sprintf('Kelembapan %.0f %% di %s batas %g %%', $h, $high ? 'atas' : 'bawah', $lim[$high ? 'humidity_max' : 'humidity_min']),
                'Kelembapan ruangan', $high ? 'Nyalakan dehumidifier.' : 'Nyalakan humidifier dan waspadai listrik statis.');
        }
        if ($w !== null && $lim['power_limit_w'] && $w > $lim['power_limit_w']) {
            $add('server', 'LOAD_SPIKE', 'CRITICAL', sprintf('Daya %.0f W melebihi batas rak %g W', $w, $lim['power_limit_w']),
                'Non-listrik (server)', 'Cek proses server dan perangkat baru di rak.');
        }
        if ($t === null || $r['sensor_status'] === 'NOT_DETECTED') {
            $add('sensor', 'SENSOR_FAULT', 'WARNING', $t === null ? 'DHT22 inlet tidak terbaca' : 'PZEM-004T belum pernah terbaca sejak node menyala',
                'Sensor', 'Cek kabel data, VCC, dan GND sensor pada node.');
        }
        $found = array_values($found);
        usort($found, fn ($a, $b) => ($b['severity'] === 'CRITICAL') <=> ($a['severity'] === 'CRITICAL'));

        return [
            'status' => $found[0]['severity'] ?? 'NORMAL', 'label' => $found[0]['label'] ?? 'AI_UNAVAILABLE',
            'anomaly_score' => null, 'time_to_critical_min' => null, 'model_ready' => false, 'ai_down' => true, 'findings' => $found,
        ];
    }
}
