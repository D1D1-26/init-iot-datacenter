<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class Incident extends Model
{
    protected $dateFormat = 'Y-m-d H:i:s.vP';

    protected $guarded = [];

    protected function casts(): array
    {
        return [
            'reasons' => 'array', 'score' => 'float', 'time_to_critical_min' => 'float', 'is_backfill' => 'boolean',
            'opened_at' => 'datetime', 'last_seen_at' => 'datetime', 'cleared_at' => 'datetime',
            'acknowledged_at' => 'datetime', 'resolved_at' => 'datetime',
        ];
    }

    public function node(): BelongsTo
    {
        return $this->belongsTo(Node::class);
    }

    public function acknowledger(): BelongsTo
    {
        return $this->belongsTo(User::class, 'acknowledged_by');
    }

    /** Gangguannya masih berlangsung dan belum ditutup orang. */
    public function scopeActive(Builder $query): void
    {
        $query->whereNull('cleared_at')->where('status', '!=', 'resolved');
    }

    public function toApi(): array
    {
        return [
            'id' => $this->id,
            'node' => $this->node->only('node_id', 'name', 'department_room', 'is_simulated'),
            'type' => $this->type, 'family' => $this->family, 'severity' => $this->severity,
            'status' => $this->status, 'active' => $this->cleared_at === null && $this->status !== 'resolved',
            'score' => $this->score, 'layer' => $this->layer, 'root_cause' => $this->root_cause,
            'reasons' => $this->reasons ?? [], 'recommendation' => $this->recommendation,
            'time_to_critical_min' => $this->time_to_critical_min,
            'opened_at' => $this->opened_at?->toISOString(), 'last_seen_at' => $this->last_seen_at?->toISOString(),
            'cleared_at' => $this->cleared_at?->toISOString(), 'acknowledged_at' => $this->acknowledged_at?->toISOString(),
            'acknowledged_by' => $this->acknowledger?->name,
            'feedback' => $this->feedback, 'note' => $this->note, 'is_backfill' => $this->is_backfill,
        ];
    }
}
