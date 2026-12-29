<?php

namespace App\Console\Commands;

use App\Models\Node;
use App\Models\SecurityEvent;
use App\Services\IncidentManager;
use App\Services\MqttPublisher;
use App\Services\TelemetryIngestor;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Str;
use PhpMqtt\Client\MqttClient;
use Throwable;

/** Penerima MQTT: menyimpan data, meminta penilaian AI, lalu mengirim status kembali ke node. */
class MqttListen extends Command
{
    protected $signature = 'mqtt:listen';

    protected $description = 'Menerima telemetri node dari broker MQTT';

    private float $lastTick = 0;

    private float $startedAt;

    private array $securityWindow = [0, 0];

    public function __construct(private TelemetryIngestor $ingestor, private IncidentManager $incidents)
    {
        parent::__construct();
    }

    public function handle(): int
    {
        $this->startedAt = microtime(true);
        // Node yang diam sejak sebelum penerima menyala bukan gangguan baru
        Node::where('status', '!=', 'PENDING')->where('last_seen_at', '<', now()->subSeconds(config('init.offline_after')))->get()
            ->filter(fn (Node $n) => $n->last_seen_at->lt(now()->subSeconds($n->offlineAfter())))
            ->each->update(['status' => 'OFFLINE', 'label' => 'NODE_OFFLINE']);

        while (true) {
            $mqtt = MqttPublisher::client('init-backend');
            try {
                $mqtt->connect(MqttPublisher::settings(), true);
                $this->say('Terhubung ke broker MQTT');
                $mqtt->subscribe('init/nodes/+/telemetry', fn ($t, $m) => $this->guard(fn () => $this->telemetry($mqtt, $t, $m)), 1);
                $mqtt->subscribe('init/nodes/+/batch', fn ($t, $m) => $this->guard(fn () => $this->batch($mqtt, $t, $m)), 1);
                $mqtt->subscribe('init/nodes/+/online', fn ($t, $m) => $this->guard(fn () => $this->online($mqtt, $t, $m)), 1);
                $mqtt->subscribe('init/system/security', fn ($t, $m) => $this->guard(fn () => $this->security($m)), 1);
                $mqtt->registerLoopEventHandler(fn () => $this->guard(fn () => $this->tick()));
                $mqtt->loop(true);
            } catch (Throwable $e) {
                $this->say('Broker terputus: '.$e->getMessage().'. Mencoba lagi 2 detik.');
                sleep(2);
            }
        }
    }

    private function telemetry(MqttClient $mqtt, string $topic, string $message): void
    {
        if (! $node = $this->node($topic)) {
            return;
        }
        $status = $this->ingestor->live($node, json_decode($message, true, 16));
        if (! $status) {
            return;
        }
        $mqtt->publish("init/nodes/{$node->node_id}/status", json_encode($status));
        if ($status['alert']) {
            $this->say("{$node->node_id} {$status['status']} {$status['label']}: {$status['reason']}");
        }
    }

    private function batch(MqttClient $mqtt, string $topic, string $message): void
    {
        $data = json_decode($message, true, 16);
        if (! ($node = $this->node($topic)) || ! is_array($data['items'] ?? null) || ! is_string($data['batch_id'] ?? null)) {
            return;
        }
        $saved = $this->ingestor->batch($node, $data['items']);
        $mqtt->publish("init/nodes/{$node->node_id}/command", json_encode(['type' => 'batch_ack', 'batch_id' => $data['batch_id']]), 1);
        $this->say("{$node->node_id} data tertunda: {$saved} baris baru dari ".count($data['items']));
    }

    private function online(MqttClient $mqtt, string $topic, string $message): void
    {
        $node = $this->node($topic);
        if (! $node || $message !== 'online') {
            return;
        }
        // Perangkat baru tersambung: pastikan pengaturannya sama dengan yang di web
        $mqtt->publish("init/nodes/{$node->node_id}/command", MqttPublisher::configCommand($node), 1);
        if ($node->is_simulated) {
            // Simulator baru menyala: kirim ulang skenario yang terakhir dipilih
            $mqtt->publish("init/nodes/{$node->node_id}/command", MqttPublisher::simCommand($node), 1);
        }
    }

    private function security(string $message): void
    {
        [$minute, $count] = $this->securityWindow;
        $this->securityWindow = $minute === intdiv(time(), 60) ? [$minute, $count + 1] : [intdiv(time(), 60), 1];
        if ($this->securityWindow[1] > 200 || ! is_array($e = json_decode($message, true, 8))) {
            return;      // serangan banjir tidak boleh memenuhi database
        }
        SecurityEvent::create(array_map(
            fn ($v) => is_scalar($v) ? Str::limit((string) $v, 200, '') : null,
            array_intersect_key($e, array_flip(['type', 'ip', 'client_id', 'username', 'topic', 'detail']))));
    }

    private function tick(): void
    {
        if (microtime(true) - $this->lastTick < 2) {
            return;
        }
        $this->lastTick = microtime(true);
        Cache::put('init.listener', time(), 30);
        $this->incidents->clearStale();
        if (microtime(true) - $this->startedAt < config('init.offline_after')) {
            return;
        }
        Node::where('is_active', true)->whereNotIn('status', ['OFFLINE'])
            ->where('last_seen_at', '<', now()->subSeconds(config('init.offline_after')))
            ->get()->filter(fn (Node $n) => $n->last_seen_at->lt(now()->subSeconds($n->offlineAfter())))->each(function (Node $node) {
                $this->incidents->nodeOffline($node);
                $this->say("{$node->node_id} OFFLINE");
            });
    }

    private function node(string $topic): ?Node
    {
        return Node::where('node_id', explode('/', $topic)[2] ?? '')->where('is_active', true)->first();
    }

    /** Satu pesan rusak tidak boleh mematikan penerima. */
    private function guard(callable $work): void
    {
        try {
            $work();
        } catch (Throwable $e) {
            report($e);
            $this->say('Kesalahan: '.$e->getMessage());
        }
    }

    private function say(string $text): void
    {
        $this->line(now('Asia/Jakarta')->format('H:i:s').' '.$text);
    }
}
