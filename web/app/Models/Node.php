<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\HasMany;
use Illuminate\Support\Str;

class Node extends Model
{
    protected $dateFormat = 'Y-m-d H:i:s.vP';

    protected $fillable = [
        'node_id', 'name', 'building_id', 'department_room', 'server_tier_role', 'cooling_profile',
        'is_simulated', 'is_active', 'api_key_hash', 'temp_limit_c', 'volt_min', 'volt_max', 'power_limit_w',
        'humidity_min', 'humidity_max', 'sample_interval_s',
        'status', 'label', 'latest', 'sim_config', 'last_recorded_at', 'last_seen_at', 'model_trained_at',
    ];

    protected $hidden = ['api_key_hash'];

    protected function casts(): array
    {
        return [
            'is_simulated' => 'boolean', 'is_active' => 'boolean',
            'temp_limit_c' => 'float', 'volt_min' => 'float', 'volt_max' => 'float', 'power_limit_w' => 'float',
            'humidity_min' => 'float', 'humidity_max' => 'float', 'sample_interval_s' => 'integer',
            'latest' => 'array', 'sim_config' => 'array',
            'last_recorded_at' => 'datetime', 'last_seen_at' => 'datetime', 'model_trained_at' => 'datetime',
        ];
    }

    public function getRouteKeyName(): string
    {
        return 'node_id';
    }

    public function telemetry(): HasMany
    {
        return $this->hasMany(Telemetry::class);
    }

    public function incidents(): HasMany
    {
        return $this->hasMany(Incident::class);
    }

    /** Batas yang dipakai AI, penjaga cadangan, dan alarm di perangkat. */
    public function limits(): array
    {
        $profiles = config('init.cooling_profiles');

        return $this->only('temp_limit_c', 'humidity_min', 'humidity_max', 'volt_min', 'volt_max', 'power_limit_w')
            + ['thermal_roc_warn' => ($profiles[$this->cooling_profile] ?? reset($profiles))['roc_warn']];
    }

    /**
     * Pengaturan yang dikirim ke perangkat. "rev" adalah sidik jari isinya: perangkat mengirimnya kembali
     * di tiap telemetri, jadi server tahu apakah perangkat sudah memakai pengaturan terbaru.
     */
    public function deviceConfig(): array
    {
        $values = ['active' => $this->is_active, 'sample_interval_s' => $this->sample_interval_s] + $this->limits();

        return ['rev' => crc32(json_encode($values))] + $values;
    }

    /** true = perangkat memakai pengaturan terbaru, null = perangkat belum pernah melapor. */
    public function configSynced(): ?bool
    {
        $rev = $this->latest['health']['config_rev'] ?? null;

        return $rev === null ? null : $rev === $this->deviceConfig()['rev'];
    }

    /** Detik tanpa data sampai node dianggap offline, menyesuaikan interval pengiriman node ini. */
    public function offlineAfter(): int
    {
        return max(config('init.offline_after'), 3 * $this->sample_interval_s + 5);
    }

    /** Kunci asli hanya dikembalikan sekali; database menyimpan hash-nya saja. */
    public function issueKey(?string $key = null): string
    {
        $key ??= Str::random(40);
        $this->api_key_hash = hash('sha256', $key);

        return $key;
    }
}
