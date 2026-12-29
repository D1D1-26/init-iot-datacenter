<?php

namespace App\Services;

use App\Models\Incident;
use App\Models\Node;
use Carbon\CarbonInterface;

/**
 * Satu kejadian = satu insiden per keluarga gangguan per node.
 * Selama gangguan berlangsung, insidennya diperbarui (label/tingkat boleh naik), bukan dibuat ulang.
 */
class IncidentManager
{
    private const RANK = ['WARNING' => 1, 'CRITICAL' => 2];

    /** @return bool true jika ada insiden baru atau tingkatnya naik */
    public function sync(Node $node, array $result, CarbonInterface $at): bool
    {
        $news = false;
        foreach ($result['findings'] ?? [] as $f) {
            $news = $this->record($node, $f, $at, $result['anomaly_score'] ?? null, $result['time_to_critical_min'] ?? null) || $news;
        }

        return $news;
    }

    public function record(Node $node, array $f, CarbonInterface $at, ?float $score, ?float $ttc): bool
    {
        $open = Incident::where('node_id', $node->id)->where('family', $f['family'])
            ->whereNull('cleared_at')->latest('id')->first();
        $detail = [
            'layer' => $f['layer'], 'reasons' => $f['reasons'], 'root_cause' => $f['root_cause'],
            'recommendation' => $f['recommendation'], 'score' => $score,
        ];
        if (! $open) {
            Incident::create($detail + [
                'node_id' => $node->id, 'family' => $f['family'], 'type' => $f['label'], 'severity' => $f['severity'],
                'status' => 'open', 'opened_at' => $at, 'last_seen_at' => $at, 'time_to_critical_min' => $ttc,
            ]);

            return true;
        }

        $open->last_seen_at = $at;
        $open->time_to_critical_min = $ttc;
        $escalated = self::RANK[$f['severity']] > self::RANK[$open->severity];
        // Diagnosis boleh berubah selama tingkatnya tidak turun, mis. padam lokal -> padam total
        if ($escalated || ($f['severity'] === $open->severity && $f['label'] !== $open->type)) {
            $open->fill($detail + ['type' => $f['label'], 'severity' => $f['severity']]);
            if ($escalated) {
                $open->status = 'open';
            }
        }
        $open->save();

        return $escalated;
    }

    /** Menutup insiden yang kondisinya sudah hilang, hanya untuk node yang masih mengirim data. */
    public function clearStale(): void
    {
        $limit = now()->subSeconds(config('init.clear_after'));
        Incident::whereNull('cleared_at')->where('family', '!=', 'connectivity')->where('last_seen_at', '<', $limit)
            ->whereHas('node', fn ($q) => $q->where('status', '!=', 'OFFLINE')->where('last_seen_at', '>=', $limit))
            ->get()->each(fn (Incident $i) => $this->close($i, $i->last_seen_at));
    }

    public function nodeOffline(Node $node): void
    {
        $node->update(['status' => 'OFFLINE', 'label' => 'NODE_OFFLINE']);
        $this->record($node, [
            'family' => 'connectivity', 'label' => 'NODE_OFFLINE', 'severity' => 'WARNING', 'layer' => 'server',
            'root_cause' => 'Jaringan', 'reasons' => ['Tidak ada data lebih dari '.$node->offlineAfter().' detik'],
            'recommendation' => 'Cek Wi-Fi dan daya node. Data selama offline disimpan node dan dikirim saat tersambung.',
        ], now(), null, null);
    }

    public function nodeOnline(Node $node): void
    {
        Incident::where('node_id', $node->id)->where('family', 'connectivity')->whereNull('cleared_at')
            ->get()->each(fn (Incident $i) => $this->close($i, now()));
    }

    /**
     * Data susulan: setiap rentang dengan diagnosis yang sama menjadi satu insiden yang sudah selesai.
     *
     * @param  list<array{at: CarbonInterface, result: array}>  $rows  terurut waktu
     */
    public function recordBackfill(Node $node, array $rows): void
    {
        foreach ($rows as ['at' => $at, 'result' => $result]) {
            foreach ($result['findings'] ?? [] as $f) {
                $near = Incident::where('node_id', $node->id)->where('type', $f['label'])
                    ->where('opened_at', '<=', $at)
                    ->where(fn ($q) => $q->whereNull('cleared_at')
                        ->orWhere('last_seen_at', '>=', $at->subSeconds(config('init.clear_after'))))
                    ->latest('opened_at')->first();
                if ($near) {
                    if ($near->cleared_at && $at->gt($near->last_seen_at)) {
                        $near->update(['last_seen_at' => $at, 'cleared_at' => $at]);
                    }

                    continue;
                }
                Incident::create([
                    'node_id' => $node->id, 'family' => $f['family'], 'type' => $f['label'], 'severity' => $f['severity'],
                    'status' => 'resolved', 'layer' => $f['layer'], 'root_cause' => $f['root_cause'],
                    'reasons' => $f['reasons'], 'recommendation' => $f['recommendation'], 'score' => $result['anomaly_score'],
                    'opened_at' => $at, 'last_seen_at' => $at, 'cleared_at' => $at, 'resolved_at' => now(), 'is_backfill' => true,
                ]);
            }
        }
    }

    /** Node dinonaktifkan: gangguannya tidak lagi dipantau, jadi tidak boleh menggantung sebagai aktif. */
    public function closeAll(Node $node): void
    {
        Incident::where('node_id', $node->id)->whereNull('cleared_at')->get()->each(fn (Incident $i) => $this->close($i, now()));
    }

    private function close(Incident $incident, CarbonInterface $at): void
    {
        $incident->cleared_at = $at;
        if ($incident->status !== 'resolved') {
            $incident->status = 'resolved';
            $incident->resolved_at = now();
        }
        $incident->save();
    }
}
