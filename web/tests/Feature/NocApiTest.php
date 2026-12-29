<?php

namespace Tests\Feature;

use App\Models\Incident;
use App\Models\Node;
use App\Models\Telemetry;
use App\Models\User;
use App\Services\MqttPublisher;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Http;
use Tests\TestCase;

class NocApiTest extends TestCase
{
    use RefreshDatabase;

    private User $admin;

    private User $technician;

    private Node $node;

    protected function setUp(): void
    {
        parent::setUp();
        Http::fake();
        $this->admin = User::factory()->create()->forceFill(['role' => 'admin']);
        $this->admin->save();
        $this->technician = User::factory()->create()->refresh();
        $this->node = $this->makeNode('INIT-NODE-02', true);
    }

    private function makeNode(string $id, bool $simulated): Node
    {
        $node = new Node(['node_id' => $id, 'name' => $id, 'building_id' => 'B', 'department_room' => 'R', 'server_tier_role' => 'S',
            'cooling_profile' => 'C', 'is_simulated' => $simulated]);
        $node->issueKey();
        $node->save();

        return $node->refresh();
    }

    private function incident(): Incident
    {
        return Incident::create(['node_id' => $this->node->id, 'family' => 'power', 'type' => 'VOLTAGE_SAG', 'severity' => 'WARNING',
            'status' => 'open', 'reasons' => ['x'], 'opened_at' => now(), 'last_seen_at' => now()]);
    }

    public function test_guests_cannot_read_anything(): void
    {
        foreach (['overview', 'nodes', 'incidents', 'comparison?nodes=INIT-NODE-02', 'security-events'] as $path) {
            $this->getJson("/api/v1/$path")->assertUnauthorized();
        }
        $this->get('/rak/INIT-NODE-02')->assertRedirect('/login');
        $this->get('/register')->assertNotFound();
    }

    public function test_technician_can_watch_but_not_manage(): void
    {
        $this->actingAs($this->technician);
        $overview = $this->getJson('/api/v1/overview')->assertOk()->assertJsonPath('nodes.0.node_id', 'INIT-NODE-02');
        $this->assertStringNotContainsString($this->node->api_key_hash, $overview->getContent());
        $this->withoutVite()->get('/rak/INIT-NODE-02')->assertOk();

        $this->get('/simulator')->assertForbidden();
        $this->getJson('/api/v1/security-events')->assertForbidden();
        $this->postJson('/api/v1/simulation', ['nodes' => ['INIT-NODE-02'], 'scenario' => 'blackout'])->assertForbidden();
        $this->postJson('/api/v1/nodes', [])->assertForbidden();
        $this->postJson('/api/v1/nodes/INIT-NODE-02/key')->assertForbidden();
    }

    public function test_technician_handles_incident_and_gives_feedback(): void
    {
        $id = $this->incident()->id;
        $this->actingAs($this->technician);
        $this->postJson("/api/v1/incidents/$id/acknowledge")->assertOk()
            ->assertJsonPath('incident.status', 'acknowledged')->assertJsonPath('incident.acknowledged_by', $this->technician->name);
        $this->postJson("/api/v1/incidents/$id/feedback", ['feedback' => 'ngawur'])->assertUnprocessable();
        $this->postJson("/api/v1/incidents/$id/feedback", ['feedback' => 'valid', 'note' => 'MCB turun'])->assertOk();
        $this->postJson("/api/v1/incidents/$id/resolve")->assertJsonPath('incident.active', false);
        $this->getJson('/api/v1/incidents')->assertJsonPath('feedback.valid', 1)->assertJsonPath('incidents.0.note', 'MCB turun');
    }

    public function test_admin_registers_node_and_key_is_shown_once(): void
    {
        $this->actingAs($this->admin);
        $body = ['node_id' => 'INIT-NODE-05', 'name' => 'Rak 5', 'building_id' => 'B', 'department_room' => 'R', 'server_tier_role' => 'S', 'cooling_profile' => 'PAC_24H'];
        $key = $this->postJson('/api/v1/nodes', $body)->assertCreated()->json('api_key');
        $this->assertSame(hash('sha256', $key), Node::where('node_id', 'INIT-NODE-05')->value('api_key_hash'));
        $this->assertStringNotContainsString($key, $this->getJson('/api/v1/nodes')->getContent());
        $this->postJson('/api/v1/nodes', $body)->assertJsonValidationErrorFor('node_id');
        $this->patchJson('/api/v1/nodes/INIT-NODE-05', ['temp_limit_c' => 32])->assertJsonPath('node.temp_limit_c', 32);
    }

    public function test_saving_limits_pushes_them_to_the_device(): void
    {
        $this->actingAs($this->admin);
        $sent = [];
        $this->mock(MqttPublisher::class)->shouldReceive('sendConfig')->andReturnUsing(function (Node $n) use (&$sent) {
            $sent[] = $n->deviceConfig();
        });
        $this->patchJson('/api/v1/nodes/INIT-NODE-02', ['temp_limit_c' => 30.5, 'humidity_max' => 70, 'sample_interval_s' => 10, 'cooling_profile' => 'AC_SPLIT'])
            ->assertOk()->assertJsonPath('node.temp_limit_c', 30.5)->assertJsonPath('node.config_synced', null);
        $this->assertSame([30.5, 70.0, 10, 1.2, true], [$sent[0]['temp_limit_c'], $sent[0]['humidity_max'], $sent[0]['sample_interval_s'], $sent[0]['thermal_roc_warn'], $sent[0]['active']]);

        $this->patchJson('/api/v1/nodes/INIT-NODE-02', ['name' => 'Nama baru'])->assertOk();
        $this->assertCount(1, $sent, 'Ganti nama tidak perlu dikirim ke perangkat');

        $this->node->refresh()->update(['latest' => ['health' => ['config_rev' => $sent[0]['rev']]]]);
        $this->getJson('/api/v1/nodes/INIT-NODE-02')->assertJsonPath('node.config_synced', true);
        foreach (['temp_limit_c' => 99, 'humidity_min' => 70, 'sample_interval_s' => 1, 'cooling_profile' => 'KIPAS'] as $field => $bad) {
            $this->patchJson('/api/v1/nodes/INIT-NODE-02', [$field => $bad])->assertJsonValidationErrorFor($field);
        }
    }

    public function test_settings_are_saved_even_when_broker_is_down(): void
    {
        $this->mock(MqttPublisher::class)->shouldReceive('sendConfig')->once()->andThrow(new \RuntimeException('mati'));
        $this->actingAs($this->admin)->patchJson('/api/v1/nodes/INIT-NODE-02', ['temp_limit_c' => 31])->assertOk();
        $this->assertSame(31.0, $this->node->refresh()->temp_limit_c);
    }

    public function test_deactivating_a_node_tells_the_device_and_closes_its_incidents(): void
    {
        $incident = $this->incident();
        $this->mock(MqttPublisher::class)->shouldReceive('sendConfig')->once()->withArgs(fn (Node $n) => $n->deviceConfig()['active'] === false);
        $this->actingAs($this->admin)->patchJson('/api/v1/nodes/INIT-NODE-02', ['is_active' => false])->assertJsonPath('node.status', 'PENDING');
        $this->assertNotNull($incident->refresh()->cleared_at);
        $this->getJson('/api/v1/overview')->assertJsonCount(0, 'nodes')->assertJsonCount(0, 'incidents');
    }

    public function test_only_a_node_without_history_can_be_deleted(): void
    {
        $this->makeNode('SALAH-KETIK', false);
        $used = $this->makeNode('INIT-NODE-01', false);
        $used->update(['last_seen_at' => now()]);
        $this->actingAs($this->technician)->deleteJson('/api/v1/nodes/SALAH-KETIK')->assertForbidden();
        $this->actingAs($this->admin)->deleteJson('/api/v1/nodes/SALAH-KETIK')->assertOk();
        $this->deleteJson('/api/v1/nodes/INIT-NODE-01')->assertUnprocessable();
        $this->deleteJson('/api/v1/nodes/INIT-NODE-02')->assertUnprocessable();
        $this->assertSame(['INIT-NODE-01', 'INIT-NODE-02'], Node::orderBy('node_id')->pluck('node_id')->all());
    }

    public function test_the_last_admin_cannot_delete_the_account(): void
    {
        $this->actingAs($this->admin)->delete('/settings/profile', ['password' => 'password'])->assertSessionHasErrors('password');
        $this->assertNotNull($this->admin->fresh());
    }

    public function test_only_simulated_nodes_can_be_controlled(): void
    {
        $this->makeNode('INIT-NODE-01', false);
        $this->actingAs($this->admin);
        $this->mock(MqttPublisher::class)->shouldReceive('sendSimulation')->once();
        $this->postJson('/api/v1/simulation', ['nodes' => ['INIT-NODE-01'], 'scenario' => 'blackout'])->assertUnprocessable();
        $this->postJson('/api/v1/simulation', ['nodes' => ['INIT-NODE-02'], 'scenario' => 'custom', 'params' => ['voltage' => 9999]])->assertUnprocessable();
        $this->postJson('/api/v1/simulation', ['nodes' => ['INIT-NODE-02'], 'scenario' => 'custom', 'params' => ['voltage' => 198]])->assertOk();
        $this->assertEquals(['scenario' => 'custom', 'params' => ['voltage' => 198]], $this->node->refresh()->sim_config);
    }

    public function test_comparison_averages_points_into_buckets(): void
    {
        $bucket = intdiv(now()->timestamp - 60, 6) * 6;
        foreach ([220, 222] as $i => $volt) {
            Telemetry::insert(['node_id' => $this->node->id, 'recorded_at' => now()->setTimestamp($bucket + $i * 3), 'ac_voltage_rms' => $volt]);
        }
        $this->actingAs($this->technician)->getJson('/api/v1/comparison?nodes=INIT-NODE-02&range=15m')->assertOk()
            ->assertJsonCount(1, 'series.0.points')->assertJsonPath('series.0.points.0.ac_voltage_rms', 221);
        $this->getJson('/api/v1/comparison?nodes='.urlencode("' OR 1=1 --"))->assertUnprocessable();
        $this->getJson('/api/v1/comparison?nodes=INIT-NODE-02&range=99y')->assertUnprocessable();
    }

    public function test_every_page_renders_for_admin_with_security_headers(): void
    {
        $this->withoutVite()->actingAs($this->admin);
        foreach (['dashboard', 'telemetri', 'insiden', 'node', 'simulator', 'keamanan', 'rak/INIT-NODE-02'] as $path) {
            $this->get("/$path")->assertOk()->assertHeader('X-Frame-Options', 'DENY')->assertHeader('X-Content-Type-Options', 'nosniff');
        }
        $this->get('/rak/INIT-NODE-02/qr.svg')->assertOk()->assertHeader('Content-Type', 'image/svg+xml');
    }
}
