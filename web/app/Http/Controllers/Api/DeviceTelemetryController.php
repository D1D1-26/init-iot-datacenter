<?php

namespace App\Http\Controllers\Api;

use App\Http\Controllers\Controller;
use App\Models\Node;
use App\Models\SecurityEvent;
use App\Services\TelemetryIngestor;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;

/** Jalur HTTP untuk perangkat: header X-Node-Id dan X-Api-Key. */
class DeviceTelemetryController extends Controller
{
    public function store(Request $request, TelemetryIngestor $ingestor): JsonResponse
    {
        $status = $ingestor->live($this->node($request), $request->json()->all(), 'http');

        return $status ? response()->json($status) : response()->json(['message' => 'Data ditolak'], 422);
    }

    public function batch(Request $request, TelemetryIngestor $ingestor): JsonResponse
    {
        $node = $this->node($request);
        $request->validate(['items' => ['required', 'array', 'max:200']]);

        return response()->json(['saved' => $ingestor->batch($node, $request->json('items'), 'http')]);
    }

    /** Pengaturan node untuk perangkat. Node nonaktif tetap boleh membacanya supaya tahu dirinya dinonaktifkan. */
    public function config(Request $request, string $nodeId): JsonResponse
    {
        $node = $this->node($request, activeOnly: false);
        abort_if($node->node_id !== $nodeId, 403, 'Node hanya boleh membaca pengaturannya sendiri.');

        return response()->json($node->deviceConfig());
    }

    private function node(Request $request, bool $activeOnly = true): Node
    {
        $node = Node::where('node_id', (string) $request->header('X-Node-Id'))
            ->when($activeOnly, fn ($q) => $q->where('is_active', true))->first();
        if (! $node || ! hash_equals($node->api_key_hash, hash('sha256', (string) $request->header('X-Api-Key')))) {
            SecurityEvent::create([
                'type' => 'AUTH_FAILED', 'ip' => $request->ip(), 'topic' => 'http', 'detail' => 'API key salah',
                'username' => mb_substr((string) $request->header('X-Node-Id'), 0, 64) ?: null,
            ]);
            abort(401, 'API key salah');
        }

        return $node;
    }
}
