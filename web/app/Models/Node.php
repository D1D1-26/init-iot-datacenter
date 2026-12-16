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
        'status', 'label', 'latest', 'sim_config', 'last_recorded_at', 'last_seen_at', 'model_trained_at',
    ];

    protected $hidden = ['api_key_hash'];

    protected function casts(): array
    {
        return [
            'is_simulated' => 'boolean', 'is_active' => 'boolean',
            'temp_limit_c' => 'float', 'volt_min' => 'float', 'volt_max' => 'float', 'power_limit_w' => 'float',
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

    public function limits(): array
    {
        return $this->only('temp_limit_c', 'volt_min', 'volt_max', 'power_limit_w');
    }

    /** Kunci asli hanya dikembalikan sekali; database menyimpan hash-nya saja. */
    public function issueKey(?string $key = null): string
    {
        $key ??= Str::random(40);
        $this->api_key_hash = hash('sha256', $key);

        return $key;
    }
}
