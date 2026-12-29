<?php

namespace App\Services;

use App\Models\Node;
use Illuminate\Http\Client\PendingRequest;
use Illuminate\Http\Client\Response;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Throwable;

/** Satu-satunya pintu ke layanan AI Python. */
class AiClient
{
    /** Detik jeda setelah AI gagal, supaya satu layanan macet tidak menahan antrean semua node. */
    private const PAUSE = 10;

    private float $retryAt = 0;

    /** @return array|null null jika layanan AI tidak bisa dihubungi */
    public function predict(Node $node, array $reading, float $ts, array $context): ?array
    {
        if (microtime(true) < $this->retryAt) {
            return null;
        }
        $result = $this->safely(fn () => $this->http()->post('/api/v1/ai/predict', [
            'node_id' => $node->node_id, 'ts' => $ts, 'reading' => $reading,
            'limits' => (object) $node->limits(), 'context' => $context,
        ]));
        $this->retryAt = $result === null ? microtime(true) + self::PAUSE : 0;

        return $result;
    }

    /** @param  list<array{ts: float, reading: array}>  $items */
    public function predictBackfill(Node $node, array $items): ?array
    {
        return $this->safely(fn () => $this->http(20)->post('/api/v1/ai/predict/batch', [
            'node_id' => $node->node_id, 'limits' => (object) $node->limits(), 'items' => $items,
        ]));
    }

    public function train(Node $node, array $rows): Response
    {
        return $this->http(120)->post('/api/v1/ai/train', ['node_id' => $node->node_id, 'rows' => $rows]);
    }

    public function healthy(): bool
    {
        try {
            return $this->http(1)->get('/health')->ok();
        } catch (Throwable) {
            return false;
        }
    }

    private function http(?int $timeout = null): PendingRequest
    {
        return Http::baseUrl(config('init.ai.url'))->acceptJson()
            ->withHeaders(['X-Internal-Token' => (string) config('init.ai.token')])
            ->connectTimeout(1)->timeout($timeout ?? config('init.ai.timeout'));
    }

    private function safely(callable $call): ?array
    {
        try {
            return $call()->throw()->json();
        } catch (Throwable $e) {
            Log::warning('Layanan AI gagal: '.$e->getMessage());

            return null;
        }
    }
}
