<?php

namespace App\Http\Controllers\Api;

use App\Http\Controllers\Controller;
use App\Models\Incident;
use App\Models\Node;
use App\Models\SecurityEvent;
use App\Models\Telemetry;
use App\Services\AiClient;
use App\Services\IncidentManager;
use App\Services\MqttPublisher;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Collection;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Validation\Rule;
use Throwable;

/** REST API untuk dashboard web (sesi login) dan aplikasi mobile (token Bearer). */
class NocApiController extends Controller
{
    /** rentang => [detik ke belakang, lebar satu titik grafik dalam detik] */
    private const RANGES = ['5m' => [300, 3], '15m' => [900, 6], '1h' => [3600, 15], '24h' => [86400, 300], '7d' => [604800, 1800]];

    private const SERIES = ['ac_voltage_rms', 'ac_current_rms', 'active_power_w', 'temp_inlet_c', 'temp_outlet_c', 'humidity_inlet_rh', 'anomaly_score'];

    private const SCENARIOS = ['normal', 'blackout', 'sag', 'overvoltage', 'overheat', 'airflow', 'server_down', 'load_spike', 'sensor_stuck', 'offline', 'custom'];

    public function overview(AiClient $ai): JsonResponse
    {
        $nodes = Node::where('is_active', true)->orderBy('node_id')->get();
        $spark = Telemetry::whereIn('node_id', $nodes->pluck('id'))->where('recorded_at', '>=', now()->subMinutes(5))
            ->orderBy('recorded_at')->get(['node_id', 'recorded_at', 'active_power_w', 'temp_inlet_c'])->groupBy('node_id');

        return response()->json([
            'server_time' => now()->toISOString(),
            'services' => [
                'mqtt' => time() - (int) Cache::get('init.listener', 0) < 10,
                'ai' => (bool) Cache::remember('init.ai_ok', 5, fn () => (int) $ai->healthy()),
            ],
            'nodes' => $nodes->map(fn (Node $n) => $this->nodeJson($n) + [
                'spark' => ($spark[$n->id] ?? collect())->map(fn ($t) => [
                    $t->recorded_at->getTimestampMs(), $t->active_power_w, $t->temp_inlet_c,
                ])->values(),
            ]),
            'incidents' => Incident::active()->with('node', 'acknowledger')
                ->orderByRaw("case severity when 'CRITICAL' then 0 else 1 end")->latest('opened_at')->limit(30)->get()
                ->map->toApi(),
        ]);
    }

    public function nodes(): JsonResponse
    {
        return response()->json(['nodes' => Node::orderBy('node_id')->get()->map(fn ($n) => $this->nodeJson($n))]);
    }

    public function show(Node $node): JsonResponse
    {
        return response()->json([
            'node' => $this->nodeJson($node),
            'incidents' => $node->incidents()->with('node', 'acknowledger')->latest('opened_at')->limit(15)->get()->map->toApi(),
        ]);
    }

    public function store(Request $request): JsonResponse
    {
        $data = $request->validate($this->rules() + [
            'node_id' => ['required', 'string', 'max:64', 'regex:/^[A-Z0-9-]+$/', 'unique:nodes,node_id'],
        ]);
        $node = new Node($data);
        $key = $node->issueKey();
        $node->save();

        return response()->json(['node' => $this->nodeJson($node->refresh()), 'api_key' => $key], 201);
    }

    public function update(Request $request, Node $node, MqttPublisher $mqtt, IncidentManager $incidents): JsonResponse
    {
        $data = $request->validate($this->rules(true) + ['is_active' => ['sometimes', 'boolean']]);
        $before = $node->deviceConfig()['rev'];
        $node->fill($data);
        if ($node->isDirty('is_active')) {
            // Status lama tidak berlaku lagi, baik saat dimatikan maupun saat dinyalakan kembali
            $node->fill(['status' => 'PENDING', 'label' => null]);
            $incidents->closeAll($node);
        }
        $node->save();
        if ($node->deviceConfig()['rev'] !== $before) {
            try {
                $mqtt->sendConfig($node);
            } catch (Throwable $e) {
                report($e); // sudah tersimpan; perangkat mendapatkannya saat tersambung atau pada telemetri berikutnya
            }
        }

        return response()->json(['node' => $this->nodeJson($node)]);
    }

    /** Hanya untuk salah daftar. Node yang sudah punya riwayat dinonaktifkan, bukan dihapus. */
    public function destroy(Node $node): JsonResponse
    {
        abort_if($node->is_simulated || $node->last_seen_at || $node->telemetry()->exists(), 422,
            'Node ini sudah punya riwayat data. Nonaktifkan saja supaya riwayatnya tidak hilang.');
        $node->delete();

        return response()->json(['message' => 'Node dihapus.']);
    }

    public function rotateKey(Node $node): JsonResponse
    {
        abort_if($node->is_simulated, 422, 'Kunci node simulasi diatur oleh init:setup.');
        $key = $node->issueKey();
        $node->save();

        return response()->json(['api_key' => $key]);
    }

    /** Melatih model AI node dari data normalnya sendiri. */
    public function train(Request $request, Node $node, AiClient $ai): JsonResponse
    {
        $hours = $request->validate(['hours' => ['sometimes', 'integer', 'between:1,168']])['hours'] ?? 24;
        $columns = ['ac_voltage_rms', 'ac_current_rms', 'active_power_w', 'power_factor', 'ac_frequency_hz', 'temp_inlet_c',
            'temp_outlet_c', 'humidity_inlet_rh', 'dew_point_c', 'thermal_roc_c_min', 'voltage_roc_v_s', 'sensor_status'];
        $rows = DB::table('telemetry')->where('node_id', $node->id)->where('recorded_at', '>=', now()->subHours($hours))
            ->where('label', 'NORMAL')->latest('recorded_at')->limit(30000)->get($columns);
        try {
            $response = $ai->train($node, $rows->map(fn ($r) => (array) $r)->all());
        } catch (Throwable) {
            return response()->json(['message' => 'Layanan AI tidak aktif.'], 503);
        }
        if ($response->failed()) {
            $detail = $response->json('detail');

            return response()->json(['message' => is_string($detail) ? $detail : 'Pelatihan gagal.'], 422);
        }
        $node->update(['model_trained_at' => now()]);

        return response()->json($response->json());
    }

    public function telemetry(Request $request, Node $node): JsonResponse
    {
        return response()->json($this->series(collect([$node]), $this->range($request)));
    }

    public function comparison(Request $request): JsonResponse
    {
        $ids = array_slice(array_filter(explode(',', (string) $request->query('nodes'))), 0, 8);
        $nodes = Node::whereIn('node_id', $ids)->orderBy('node_id')->get();
        abort_if($nodes->isEmpty(), 422, 'Pilih minimal satu node.');

        return response()->json($this->series($nodes, $this->range($request)));
    }

    public function incidents(Request $request): JsonResponse
    {
        $f = $request->validate([
            'state' => ['sometimes', Rule::in(['active', 'all', 'unreviewed'])],
            'family' => ['sometimes', 'nullable', 'string', 'max:20'],
            'node' => ['sometimes', 'nullable', 'string', 'max:64'],
        ]);
        $state = $f['state'] ?? 'all';
        $list = Incident::with('node', 'acknowledger')
            ->when($state === 'active', fn ($q) => $q->active())
            ->when($state === 'unreviewed', fn ($q) => $q->whereNull('feedback'))
            ->when($f['family'] ?? null, fn ($q, $v) => $q->where('family', $v))
            ->when($f['node'] ?? null, fn ($q, $v) => $q->whereHas('node', fn ($n) => $n->where('node_id', $v)))
            ->latest('opened_at')->limit(100)->get();
        $feedback = Incident::whereNotNull('feedback')->selectRaw('feedback, count(*) as total')->groupBy('feedback')->pluck('total', 'feedback');

        return response()->json([
            'incidents' => $list->map->toApi(),
            'feedback' => ['valid' => (int) ($feedback['valid'] ?? 0), 'false_alarm' => (int) ($feedback['false_alarm'] ?? 0)],
        ]);
    }

    public function acknowledge(Request $request, Incident $incident): JsonResponse
    {
        if ($incident->status === 'open') {
            $incident->update(['status' => 'acknowledged', 'acknowledged_at' => now(), 'acknowledged_by' => $request->user()->id]);
        }

        return $this->incidentJson($incident);
    }

    public function resolve(Incident $incident): JsonResponse
    {
        if ($incident->status !== 'resolved') {
            $incident->update(['status' => 'resolved', 'resolved_at' => now()]);
        }

        return $this->incidentJson($incident);
    }

    public function feedback(Request $request, Incident $incident): JsonResponse
    {
        $data = $request->validate([
            'feedback' => ['required', Rule::in(['valid', 'false_alarm'])],
            'note' => ['nullable', 'string', 'max:500'],
        ]);
        $incident->update($data + ['feedback_by' => $request->user()->id]);

        return $this->incidentJson($incident);
    }

    public function simulate(Request $request, MqttPublisher $mqtt): JsonResponse
    {
        $data = $request->validate([
            'nodes' => ['required', 'array', 'min:1', 'max:20'], 'nodes.*' => ['string', 'distinct'],
            'scenario' => ['required', Rule::in(self::SCENARIOS)],
            'params' => ['sometimes', 'array:voltage,load,inlet_target,airflow'],
            'params.voltage' => ['nullable', 'numeric', 'between:100,280'],
            'params.load' => ['nullable', 'numeric', 'between:0,2'],
            'params.inlet_target' => ['nullable', 'numeric', 'between:15,45'],
            'params.airflow' => ['nullable', 'numeric', 'between:0.5,3'],
        ]);
        $nodes = Node::whereIn('node_id', $data['nodes'])->where('is_simulated', true)->get();
        abort_if($nodes->isEmpty(), 422, 'Hanya node simulasi yang bisa diatur.');
        $params = array_filter($data['params'] ?? [], fn ($v) => $v !== null);
        $nodes->each->update(['sim_config' => ['scenario' => $data['scenario'], 'params' => $params]]);
        try {
            $mqtt->sendSimulation($nodes);
        } catch (Throwable $e) {
            report($e);

            return response()->json(['message' => 'Broker MQTT tidak aktif. Skenario dikirim saat simulator tersambung lagi.'], 503);
        }

        return response()->json(['nodes' => $nodes->map(fn ($n) => $this->nodeJson($n))]);
    }

    public function securityEvents(): JsonResponse
    {
        return response()->json([
            'events' => SecurityEvent::latest('id')->limit(100)->get(),
            'totals' => (object) SecurityEvent::where('created_at', '>=', now()->subDay())->selectRaw('type, count(*) as total')
                ->groupBy('type')->orderByDesc('total')->pluck('total', 'type')->all(),
        ]);
    }

    private function nodeJson(Node $n): array
    {
        return [
            ...$n->only('node_id', 'name', 'building_id', 'department_room', 'server_tier_role', 'cooling_profile',
                'is_simulated', 'is_active', 'status', 'label', 'latest', 'sim_config',
                'temp_limit_c', 'humidity_min', 'humidity_max', 'volt_min', 'volt_max', 'power_limit_w', 'sample_interval_s'),
            'config_synced' => $n->configSynced(), 'deletable' => ! $n->is_simulated && $n->last_seen_at === null,
            'last_seen_at' => $n->last_seen_at?->toISOString(), 'model_trained_at' => $n->model_trained_at?->toISOString(),
        ];
    }

    private function incidentJson(Incident $incident): JsonResponse
    {
        return response()->json(['incident' => $incident->load('node', 'acknowledger')->toApi()]);
    }

    private function rules(bool $partial = false): array
    {
        $need = $partial ? 'sometimes' : 'required';

        return [
            'name' => [$need, 'string', 'max:80'],
            'building_id' => [$need, 'string', 'max:64'], 'department_room' => [$need, 'string', 'max:64'],
            'server_tier_role' => [$need, 'string', 'max:64'],
            'cooling_profile' => [$need, Rule::in(array_keys(config('init.cooling_profiles')))],
            'temp_limit_c' => ['sometimes', 'numeric', 'between:10,60'],
            'humidity_min' => ['sometimes', 'numeric', 'between:0,60'], 'humidity_max' => ['sometimes', 'numeric', 'between:61,100'],
            'sample_interval_s' => ['sometimes', 'integer', 'between:2,30'],
            'volt_min' => ['sometimes', 'numeric', 'between:80,220'], 'volt_max' => ['sometimes', 'numeric', 'between:221,300'],
            'power_limit_w' => ['sometimes', 'nullable', 'numeric', 'between:1,25000'],
        ];
    }

    private function range(Request $request): string
    {
        return $request->validate(['range' => ['sometimes', Rule::in(array_keys(self::RANGES))]])['range'] ?? '15m';
    }

    private function series(Collection $nodes, string $range): array
    {
        [$seconds, $bucket] = self::RANGES[$range];
        $bucket = max($bucket, $nodes->max('sample_interval_s')); // titik lebih rapat dari interval kirim membuat garis putus-putus
        $averages = implode(', ', array_map(fn ($c) => "round(avg($c)::numeric, 2)::float as $c", self::SERIES));
        $rows = DB::table('telemetry')->whereIn('node_id', $nodes->pluck('id'))->where('recorded_at', '>=', now()->subSeconds($seconds))
            ->selectRaw("node_id, (floor(extract(epoch from recorded_at) / $bucket) * $bucket * 1000)::bigint as t, $averages")
            ->groupBy('node_id', 't')->orderBy('t')->get()->groupBy('node_id');

        return [
            'range' => $range, 'bucket_s' => $bucket, 'from' => now()->subSeconds($seconds)->getTimestampMs(), 'to' => now()->getTimestampMs(),
            'series' => $nodes->map(fn (Node $n) => [
                'node_id' => $n->node_id, 'name' => $n->name, 'temp_limit_c' => $n->temp_limit_c, 'volt_min' => $n->volt_min, 'volt_max' => $n->volt_max,
                'points' => ($rows[$n->id] ?? collect())->map(fn ($r) => collect((array) $r)->except('node_id')->all())->values(),
            ])->values(),
        ];
    }
}
