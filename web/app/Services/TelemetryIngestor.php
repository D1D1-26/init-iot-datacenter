<?php

namespace App\Services;

use App\Models\Node;
use App\Models\SecurityEvent;
use App\Models\Telemetry;
use Carbon\CarbonImmutable;
use Illuminate\Support\Str;
use Illuminate\Validation\ValidationException;

/** Jalur tunggal untuk semua data node, baik lewat MQTT maupun HTTP. */
class TelemetryIngestor
{
    public function __construct(private AiClient $ai, private IncidentManager $incidents, private FallbackGuard $guard) {}

    /** @return array|null pesan status untuk node, atau null jika data ditolak */
    public function live(Node $node, mixed $payload, string $via = 'mqtt'): ?array
    {
        $now = CarbonImmutable::now();
        if (! $data = $this->parse($node, $payload, $via)) {
            return null;
        }
        $at = $data->recordedAt ?? $now;
        if (abs($at->diffInSeconds($now, true)) > config('init.max_clock_drift')) {
            return $this->refuse($node, 'TIMESTAMP_REJECTED', 'Waktu data terlalu jauh dari jam server: '.$at->toISOString(), $via);
        }
        if ($node->last_recorded_at && $at->lte($node->last_recorded_at)) {
            return $this->refuse($node, 'REPLAY_REJECTED', 'Data lama dikirim ulang: '.$at->toISOString(), $via);
        }

        $result = $this->ai->predict($node, $data->reading, $at->getPreciseTimestamp(3) / 1000, $this->context($node, $now))
            ?? $this->guard->evaluate($node, $data->reading);
        Telemetry::insertOrIgnore($this->row($node, $data, $at, $result));
        $node->update([
            'status' => $result['status'], 'label' => $result['label'],
            'last_recorded_at' => $at, 'last_seen_at' => $now,
            'latest' => $data->reading + ['health' => $data->health, 'blackout' => FallbackGuard::isBlackout($data->reading)] + [
                'anomaly_score' => $result['anomaly_score'],
                'time_to_critical_min' => $result['time_to_critical_min'],
                'model_ready' => $result['model_ready'],
                'ai_down' => $result['ai_down'] ?? false,
                'edge_anomaly_flag' => $data->edgeFlag,
                'edge_alarm' => $data->edgeAlarm,
                'findings' => $result['findings'],
            ],
        ]);
        $this->incidents->nodeOnline($node);
        $news = $this->incidents->sync($node, $result, $at);

        $config = $node->deviceConfig();

        return [
            'status' => $node->status, 'label' => $node->label, 'score' => $result['anomaly_score'],
            'reason' => Str::limit(Str::ascii($result['findings'][0]['reasons'][0] ?? ''), 60, ''),
            'alert' => $news, 'server_time_ms' => (int) CarbonImmutable::now()->getPreciseTimestamp(3),
            // Perangkat yang melewatkan kiriman langsung menyusul di sini, pada telemetri berikutnya
        ] + ($config['rev'] === ($data->health['config_rev'] ?? null) ? [] : ['config' => $config]);
    }

    /** @return int jumlah baris baru yang tersimpan */
    public function batch(Node $node, array $items, string $via = 'mqtt'): int
    {
        $now = CarbonImmutable::now();
        $rows = [];
        foreach (array_slice($items, 0, 200) as $item) {
            $data = $this->parse($node, $item, $via);
            if (! $data?->recordedAt || $data->recordedAt->gt($now->addSeconds(config('init.max_clock_drift')))
                || $data->recordedAt->lt($now->subDays(config('init.max_backfill_days')))) {
                continue;
            }
            $rows[] = $data;
        }
        if (! $rows) {
            return 0;
        }
        usort($rows, fn ($a, $b) => $a->recordedAt <=> $b->recordedAt);

        $results = $this->ai->predictBackfill($node, array_map(
            fn ($d) => ['ts' => $d->recordedAt->getPreciseTimestamp(3) / 1000, 'reading' => $d->reading], $rows))
            ?? array_map(fn ($d) => $this->guard->evaluate($node, $d->reading), $rows);
        $saved = Telemetry::insertOrIgnore(array_map(
            fn ($d, $i) => $this->row($node, $d, $d->recordedAt, $results[$i], true), $rows, array_keys($rows)));
        if ($saved) {
            $this->incidents->recordBackfill($node, array_map(
                fn ($d, $i) => ['at' => $d->recordedAt, 'result' => $results[$i]], $rows, array_keys($rows)));
        }

        return $saved;
    }

    private function parse(Node $node, mixed $payload, string $via): ?TelemetryPayload
    {
        try {
            return TelemetryPayload::parse($payload, $node->node_id);
        } catch (ValidationException $e) {
            $claimed = is_array($payload) && is_string($payload['node_id'] ?? null) ? $payload['node_id'] : null;
            $spoof = $claimed !== null && $claimed !== $node->node_id;
            $this->refuse($node, $spoof ? 'NODE_ID_MISMATCH' : 'INVALID_PAYLOAD',
                $spoof ? 'Mengaku sebagai '.Str::limit($claimed, 40) : Str::limit($e->getMessage(), 200), $via);

            return null;
        }
    }

    private function refuse(Node $node, string $type, string $detail, string $via): null
    {
        SecurityEvent::create(['type' => $type, 'username' => $node->node_id, 'detail' => $detail, 'topic' => $via]);

        return null;
    }

    /** Keadaan node lain yang masih aktif, untuk membedakan padam lokal dan padam total. */
    private function context(Node $node, CarbonImmutable $now): array
    {
        return Node::where('id', '!=', $node->id)->where('is_active', true)
            ->where('last_recorded_at', '>=', $now->subMinutes(2))->get(['node_id', 'latest', 'last_recorded_at', 'sample_interval_s'])
            ->filter(fn (Node $n) => ($n->latest['sensor_status'] ?? '') !== 'NOT_DETECTED'
                && $n->last_recorded_at->gte($now->subSeconds($this->contextWindow($n))))
            ->map(fn (Node $n) => [
                'node_id' => $n->node_id, 'ts' => $n->last_recorded_at->getPreciseTimestamp(3) / 1000,
                'blackout' => (bool) ($n->latest['blackout'] ?? false), 'window_s' => $this->contextWindow($n),
            ])->values()->all();
    }

    /** Data node lain masih dianggap terkini selama dua kali interval kirimnya. */
    private function contextWindow(Node $node): int
    {
        return max(10, 2 * $node->sample_interval_s);
    }

    private function row(Node $node, TelemetryPayload $d, CarbonImmutable $at, array $result, bool $buffered = false): array
    {
        $r = $d->reading;
        if (FallbackGuard::isBlackout($r)) {
            // PZEM ikut mati saat AC padam, jadi nilainya kosong. Untuk grafik, artinya 0.
            $r = array_merge($r, ['ac_voltage_rms' => 0, 'ac_current_rms' => 0, 'active_power_w' => 0]);
        }

        return $r + [
            'node_id' => $node->id, 'recorded_at' => $at->format('Y-m-d H:i:s.vP'), 'created_at' => now(),
            'is_buffered' => $buffered || $d->buffered, 'seq' => $d->seq,
            'wifi_rssi_dbm' => $d->health['wifi_rssi_dbm'] ?? null, 'edge_alarm' => $d->edgeFlag,
            'status' => $result['status'], 'label' => $result['label'], 'anomaly_score' => $result['anomaly_score'],
        ];
    }
}
