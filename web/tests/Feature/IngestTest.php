<?php

namespace Tests\Feature;

use App\Models\Incident;
use App\Models\Node;
use App\Models\SecurityEvent;
use App\Models\Telemetry;
use App\Services\FallbackGuard;
use App\Services\IncidentManager;
use App\Services\TelemetryIngestor;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Http;
use Tests\TestCase;

class IngestTest extends TestCase
{
    use RefreshDatabase;

    private array $ai;

    private bool $aiDown = false;

    protected function setUp(): void
    {
        parent::setUp();
        Carbon::setTestNow('2026-12-17 03:00:00');
        $this->ai = $this->aiResult();
        Http::fake(function ($request) {
            if ($this->aiDown) {
                return Http::response('', 500);
            }

            return str_ends_with($request->url(), '/batch')
                ? Http::response(array_map(fn () => $this->ai, $request['items']))
                : Http::response($this->ai);
        });
    }

    private function aiResult(?string $label = null, string $severity = 'CRITICAL', string $family = 'power'): array
    {
        $finding = ['label' => $label, 'family' => $family, 'severity' => $severity, 'layer' => 'guardrail',
            'reasons' => ['Tegangan 0 V'], 'root_cause' => 'Listrik', 'recommendation' => 'Cek MCB'];

        return ['status' => $label ? $severity : 'NORMAL', 'label' => $label ?? 'NORMAL', 'anomaly_score' => $label ? 100 : 12,
            'findings' => $label ? [$finding] : [], 'time_to_critical_min' => null, 'model_ready' => true];
    }

    private function makeNode(string $id = 'INIT-NODE-01'): Node
    {
        $node = new Node(['node_id' => $id, 'name' => $id, 'building_id' => 'B', 'department_room' => 'R', 'server_tier_role' => 'S', 'cooling_profile' => 'C']);
        $node->api_key_hash = hash('sha256', 'kunci-'.$id);
        $node->save();

        return $node->refresh();
    }

    private function payload(array $power = [], array $over = []): array
    {
        return $over + [
            'node_id' => 'INIT-NODE-01', 'timestamp_utc' => now()->toISOString(), 'is_buffered_data' => false, 'batch_seq_id' => 1,
            'device_health' => ['wifi_rssi_dbm' => -60, 'pending_queue_files' => 0],
            'rack_thermal' => ['temp_inlet_c' => 22.4, 'temp_outlet_c' => 31, 'humidity_inlet_rh' => 48],
            'pre_ups_power' => $power + ['ac_voltage_rms' => 221.5, 'ac_current_rms' => 2.4, 'active_power_w' => 498, 'sensor_status' => 'OK'],
        ];
    }

    private function send(Node $node, array $payload): ?array
    {
        return app(TelemetryIngestor::class)->live($node->refresh(), $payload);
    }

    public function test_live_data_is_stored_and_node_status_updated(): void
    {
        $node = $this->makeNode();
        $status = $this->send($node, $this->payload());

        $this->assertSame('NORMAL', $status['status']);
        $this->assertSame((int) now()->getTimestampMs(), $status['server_time_ms']);
        $this->assertDatabaseHas('telemetry', ['node_id' => $node->id, 'ac_voltage_rms' => 221.5, 'label' => 'NORMAL']);
        $this->assertSame('NORMAL', $node->refresh()->status);
        $this->assertSame(0, Incident::count());
    }

    public function test_one_outage_is_one_incident_that_escalates_then_clears(): void
    {
        $node = $this->makeNode();
        $this->ai = $this->aiResult('VOLTAGE_SAG', 'WARNING');
        $this->assertTrue($this->send($node, $this->payload())['alert']);

        Carbon::setTestNow(now()->addSeconds(3));
        $this->ai = $this->aiResult('LOCAL_DEPT_BLACKOUT');
        $blackout = ['ac_voltage_rms' => null, 'ac_current_rms' => null, 'active_power_w' => null, 'sensor_status' => 'NO_RESPONSE'];
        $this->assertTrue($this->send($node, $this->payload($blackout))['alert']);

        Carbon::setTestNow(now()->addSeconds(3));
        $this->ai = $this->aiResult('GLOBAL_POWER_OUTAGE');
        $this->send($node, $this->payload($blackout));

        $incident = Incident::sole();
        $this->assertSame(['GLOBAL_POWER_OUTAGE', 'CRITICAL', 'open'], [$incident->type, $incident->severity, $incident->status]);
        $this->assertSame(0.0, (float) Telemetry::latest('recorded_at')->first()->ac_voltage_rms);

        $this->ai = $this->aiResult();
        foreach (range(1, 6) as $_) {
            Carbon::setTestNow(now()->addSeconds(3));
            $this->send($node, $this->payload());
            app(IncidentManager::class)->clearStale();
        }
        $this->assertNotNull($incident->refresh()->cleared_at);
        $this->assertSame('resolved', $incident->status);
    }

    public function test_data_is_kept_when_ai_is_down(): void
    {
        $node = $this->makeNode();
        $this->aiDown = true;
        $this->assertSame('AI_UNAVAILABLE', $this->send($node, $this->payload())['label']);
        $this->assertSame(1, Telemetry::count());
    }

    public function test_backend_guard_replaces_ai_when_it_is_down(): void
    {
        $node = $this->makeNode();
        $node->update(['temp_limit_c' => 30, 'humidity_max' => 70]);
        $this->aiDown = true;
        $status = $this->send($node, $this->payload(over: ['rack_thermal' => ['temp_inlet_c' => 30.6, 'humidity_inlet_rh' => 75]]));
        $this->assertSame(['CRITICAL', 'THERMAL_ANOMALY_RISK', true], [$status['status'], $status['label'], $status['alert']]);
        $this->assertSame(['humidity', 'thermal'], Incident::pluck('family')->sort()->values()->all());
        $this->assertSame(FallbackGuard::LAYER, Incident::first()->layer);
        $this->assertTrue($node->refresh()->latest['ai_down']);

        $blackout = ['ac_voltage_rms' => null, 'sensor_status' => 'NO_RESPONSE'];
        $this->assertSame(1, app(TelemetryIngestor::class)->batch($node, [$this->payload($blackout, ['timestamp_utc' => now()->subMinute()->toISOString()])]));
        $this->assertTrue(Incident::where('type', 'POWER_BLACKOUT_PRE_UPS')->sole()->is_backfill);
    }

    public function test_config_travels_with_the_ack_until_the_device_reports_it(): void
    {
        $node = $this->makeNode();
        $config = $this->send($node, $this->payload())['config'];
        $this->assertSame([27.0, 20.0, 80.0, 3, true], [$config['temp_limit_c'], $config['humidity_min'], $config['humidity_max'], $config['sample_interval_s'], $config['active']]);

        Carbon::setTestNow(now()->addSeconds(3));
        $applied = $this->payload(over: ['device_health' => ['config_rev' => $config['rev']], 'edge_anomaly_flag' => true, 'edge_alarm' => 'TEMP_HIGH']);
        $this->assertArrayNotHasKey('config', $this->send($node, $applied));
        $this->assertTrue($node->refresh()->configSynced());
        $this->assertTrue((bool) Telemetry::latest('recorded_at')->first()->edge_alarm);
        $this->assertSame('TEMP_HIGH', $node->latest['edge_alarm']);

        $node->update(['temp_limit_c' => 25]);
        $this->assertFalse($node->configSynced());
        Carbon::setTestNow(now()->addSeconds(3));
        $this->assertEquals(25, $this->send($node, $this->payload(over: ['device_health' => ['config_rev' => $config['rev']]]))['config']['temp_limit_c']);
        Http::assertSent(fn ($r) => array_intersect_key((array) $r['limits'], array_flip(['temp_limit_c', 'humidity_max', 'thermal_roc_warn']))
            == ['temp_limit_c' => 25, 'humidity_max' => 80, 'thermal_roc_warn' => 0.8]);
    }

    public function test_device_reads_only_its_own_config(): void
    {
        $node = $this->makeNode();
        $this->makeNode('INIT-NODE-02');
        $auth = ['X-Node-Id' => 'INIT-NODE-01', 'X-Api-Key' => 'kunci-INIT-NODE-01'];
        $this->getJson('/api/v1/nodes/INIT-NODE-01/config', $auth)->assertOk()->assertJsonPath('active', true)->assertJsonPath('rev', $node->deviceConfig()['rev']);
        $this->getJson('/api/v1/nodes/INIT-NODE-02/config', $auth)->assertForbidden();
        $this->getJson('/api/v1/nodes/INIT-NODE-01/config')->assertUnauthorized();

        $node->update(['is_active' => false]);
        $this->getJson('/api/v1/nodes/INIT-NODE-01/config', $auth)->assertOk()->assertJsonPath('active', false);
        $this->postJson('/api/v1/telemetry', $this->payload(), $auth)->assertUnauthorized();
    }

    public function test_offline_limit_follows_the_node_interval(): void
    {
        $node = $this->makeNode();
        $this->assertSame(15, $node->offlineAfter());
        $node->sample_interval_s = 30;
        $this->assertSame(95, $node->offlineAfter());
    }

    public function test_replay_stale_and_spoofed_data_are_rejected_and_logged(): void
    {
        $node = $this->makeNode();
        $payload = $this->payload();
        $this->send($node, $payload);

        $this->assertNull($this->send($node, $payload));
        $this->assertNull($this->send($node, $this->payload(over: ['timestamp_utc' => now()->subMinutes(10)->toISOString()])));
        $this->assertNull($this->send($node, $this->payload(over: ['node_id' => 'INIT-NODE-02'])));
        $this->assertNull($this->send($node, $this->payload(['ac_voltage_rms' => '0; DROP TABLE nodes'])));

        $this->assertSame(1, Telemetry::count());
        $this->assertSame(['INVALID_PAYLOAD', 'NODE_ID_MISMATCH', 'REPLAY_REJECTED', 'TIMESTAMP_REJECTED'],
            SecurityEvent::pluck('type')->sort()->values()->all());
    }

    public function test_offline_batch_is_saved_once_as_finished_incident(): void
    {
        $node = $this->makeNode();
        $this->ai = $this->aiResult('LOCAL_DEPT_BLACKOUT');
        $items = array_map(fn ($i) => $this->payload(over: ['timestamp_utc' => now()->subSeconds(60 - 3 * $i)->toISOString()]), range(0, 9));

        $this->assertSame(10, app(TelemetryIngestor::class)->batch($node, $items));
        $this->assertSame(0, app(TelemetryIngestor::class)->batch($node, $items));

        $incident = Incident::sole();
        $this->assertTrue($incident->is_backfill);
        $this->assertSame('resolved', $incident->status);
        $this->assertEquals(27, $incident->opened_at->diffInSeconds($incident->last_seen_at));
        $this->assertSame('PENDING', $node->refresh()->status, 'Data susulan tidak mengubah status sekarang');
    }

    public function test_offline_incident_closes_when_node_returns(): void
    {
        $node = $this->makeNode();
        $this->send($node, $this->payload());
        app(IncidentManager::class)->nodeOffline($node->refresh());
        $this->assertSame('OFFLINE', $node->refresh()->status);

        Carbon::setTestNow(now()->addMinute());
        $this->send($node, $this->payload());
        $this->assertSame('NORMAL', $node->refresh()->status);
        $this->assertNotNull(Incident::sole()->cleared_at);
    }

    public function test_http_ingestion_requires_the_right_api_key(): void
    {
        $this->makeNode();
        $this->postJson('/api/v1/telemetry', $this->payload(), ['X-Node-Id' => 'INIT-NODE-01', 'X-Api-Key' => 'salah'])->assertUnauthorized();
        $this->postJson('/api/v1/telemetry', $this->payload(), ['X-Node-Id' => 'INIT-NODE-01', 'X-Api-Key' => 'kunci-INIT-NODE-01'])
            ->assertOk()->assertJsonPath('status', 'NORMAL');
        $this->assertSame('AUTH_FAILED', SecurityEvent::sole()->type);
    }
}
