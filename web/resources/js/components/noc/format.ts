import type { Family } from '@/types/noc';

/** Nama diagnosis yang dibaca orang. Kunci = label dari layanan AI. */
const LABELS: Record<string, string> = {
    NORMAL: 'Semua nilai normal',
    POWER_BLACKOUT_PRE_UPS: 'Listrik padam sebelum UPS',
    LOCAL_DEPT_BLACKOUT: 'Listrik padam di ruangan ini saja',
    GLOBAL_POWER_OUTAGE: 'Listrik padam total',
    VOLTAGE_SAG: 'Tegangan turun',
    OVERVOLTAGE: 'Tegangan berlebih',
    VOLTAGE_FLUCTUATION: 'Tegangan tidak stabil',
    THERMAL_ANOMALY_RISK: 'Risiko panas berlebih',
    AIRFLOW_RESTRICTION: 'Aliran udara terhambat',
    CONDENSATION_RISK: 'Risiko kondensasi',
    HUMIDITY_HIGH: 'Udara terlalu lembap',
    HUMIDITY_LOW: 'Udara terlalu kering',
    NON_POWER_SERVER_DOWN: 'Server mati, listrik normal',
    LOAD_DROP: 'Beban turun tidak wajar',
    LOAD_SPIKE: 'Beban naik tidak wajar',
    SENSOR_STUCK: 'Sensor macet',
    SENSOR_FAULT: 'Sensor tidak terbaca',
    PATTERN_ANOMALY: 'Pola tidak biasa',
    NODE_OFFLINE: 'Node tidak mengirim data',
    AI_UNAVAILABLE: 'Layanan AI tidak aktif',
};

export const FAMILIES: Record<Family, string> = {
    power: 'Listrik',
    thermal: 'Suhu',
    humidity: 'Kelembapan',
    server: 'Server',
    sensor: 'Sensor',
    connectivity: 'Jaringan',
    pattern: 'Pola',
};

/** Alarm yang diputuskan sendiri oleh perangkat (firmware ESP32 dan simulator). */
const EDGE_ALARMS: Record<string, string> = {
    BLACKOUT: 'listrik padam',
    TEMP_HIGH: 'suhu di atas batas',
    TEMP_RISING: 'suhu naik cepat',
    VOLT_LOW: 'tegangan di bawah batas',
    VOLT_HIGH: 'tegangan di atas batas',
    POWER_HIGH: 'daya di atas batas',
    HUMIDITY_HIGH: 'kelembapan di atas batas',
    HUMIDITY_LOW: 'kelembapan di bawah batas',
};
export const edgeText = (code: string | null | undefined) => (code ? (EDGE_ALARMS[code] ?? code) : 'tidak ada');

export const labelText = (label: string | null | undefined) => (label ? (LABELS[label] ?? label) : 'Belum ada data');
export const familyOf = (value: string) => FAMILIES[value as Family] ?? value;

/** Angka gaya Indonesia. null ditampilkan sebagai tanda strip, bukan 0. */
export function num(value: number | null | undefined, digits = 0): string {
    return value === null || value === undefined
        ? '–'
        : value.toLocaleString('id-ID', { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export const clock = (iso: string | number, seconds = true) =>
    new Date(iso).toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit', ...(seconds && { second: '2-digit' }) });

export const dateTime = (iso: string | number) =>
    new Date(iso).toLocaleString('id-ID', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' });

export function duration(fromIso: string, toIso?: string | null): string {
    const s = Math.max(0, Math.round(((toIso ? Date.parse(toIso) : Date.now()) - Date.parse(fromIso)) / 1000));
    if (s < 60) return `${s} detik`;
    if (s < 3600) return `${Math.floor(s / 60)} menit ${s % 60} detik`;
    return `${Math.floor(s / 3600)} jam ${Math.floor((s % 3600) / 60)} menit`;
}

/** Warna mengikuti node, bukan urutan tampil, jadi tidak berubah saat node lain disembunyikan. */
export const seriesColor = (index: number) => `var(--series-${(index % 8) + 1})`;
