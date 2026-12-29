<?php

namespace App\Services;

use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\Validator;
use Illuminate\Validation\ValidationException;

/** Memeriksa payload dari node, lalu meratakannya ke nama kolom yang dipakai AI dan database. */
class TelemetryPayload
{
    private const THERMAL = [
        'temp_inlet_c' => [-40, 80], 'temp_outlet_c' => [-40, 100], 'humidity_inlet_rh' => [0, 100],
        'dew_point_c' => [-60, 80], 'thermal_roc_c_min' => [-200, 200],
    ];

    private const POWER = [
        'ac_voltage_rms' => [0, 400], 'ac_current_rms' => [0, 100], 'active_power_w' => [0, 25000],
        'apparent_power_va' => [0, 45000], 'power_factor' => [0, 1], 'ac_frequency_hz' => [0, 70],
        'energy_total_kwh' => [0, 1e7], 'voltage_roc_v_s' => [-500, 500],
    ];

    private function __construct(
        public readonly array $reading,
        public readonly ?CarbonImmutable $recordedAt,
        public readonly bool $buffered,
        public readonly ?int $seq,
        public readonly array $health,
        public readonly ?bool $edgeFlag,
        public readonly ?string $edgeAlarm,
    ) {}

    /** @throws ValidationException */
    public static function parse(mixed $payload, string $nodeId): self
    {
        $rules = [
            'node_id' => ['required', 'string', 'in:'.$nodeId],
            'timestamp_utc' => ['nullable', 'date'],
            'is_buffered_data' => ['sometimes', 'boolean'],
            'batch_seq_id' => ['nullable', 'integer', 'min:0'],
            'device_health' => ['sometimes', 'array'],
            'device_health.power_source_mode' => ['nullable', 'string', 'max:20'],
            'device_health.network_link_type' => ['nullable', 'string', 'max:20'],
            'device_health.wifi_rssi_dbm' => ['nullable', 'integer', 'between:-130,0'],
            'device_health.pending_queue_files' => ['nullable', 'integer', 'min:0'],
            'device_health.config_rev' => ['nullable', 'integer', 'min:0'],
            'edge_anomaly_flag' => ['nullable', 'boolean'],
            'edge_alarm' => ['nullable', 'string', 'max:40', 'regex:/^[A-Z_]+$/'],
            'rack_thermal' => ['required', 'array'],
            'pre_ups_power' => ['required', 'array'],
            'pre_ups_power.sensor_status' => ['nullable', 'in:OK,NO_RESPONSE,NOT_DETECTED'],
        ];
        foreach (self::THERMAL as $field => [$min, $max]) {
            $rules["rack_thermal.$field"] = ['nullable', 'numeric', "between:$min,$max"];
        }
        foreach (self::POWER as $field => [$min, $max]) {
            $rules["pre_ups_power.$field"] = ['nullable', 'numeric', "between:$min,$max"];
        }
        $data = Validator::make(is_array($payload) ? $payload : [], $rules)->validate();

        $reading = [];
        foreach (array_keys(self::THERMAL) as $field) {
            $reading[$field] = self::number($data['rack_thermal'][$field] ?? null);
        }
        foreach (array_keys(self::POWER) as $field) {
            $reading[$field] = self::number($data['pre_ups_power'][$field] ?? null);
        }
        $reading['sensor_status'] = $data['pre_ups_power']['sensor_status']
            ?? ($reading['ac_voltage_rms'] === null ? 'NO_RESPONSE' : 'OK');

        return new self(
            $reading,
            isset($data['timestamp_utc']) ? CarbonImmutable::parse($data['timestamp_utc'])->utc() : null,
            (bool) ($data['is_buffered_data'] ?? false),
            $data['batch_seq_id'] ?? null,
            $data['device_health'] ?? [],
            isset($data['edge_anomaly_flag']) ? (bool) $data['edge_anomaly_flag'] : null,
            $data['edge_alarm'] ?? null,
        );
    }

    private static function number(mixed $value): ?float
    {
        return $value === null ? null : (float) $value;
    }
}
