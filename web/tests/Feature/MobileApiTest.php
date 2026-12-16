<?php

namespace Tests\Feature;

use App\Models\SecurityEvent;
use App\Models\User;
use App\Providers\AppServiceProvider;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Middleware\TrustProxies;
use Illuminate\Support\Facades\Http;
use Tests\TestCase;

/** Aplikasi mobile memakai alamat /api/v1 yang sama dengan web, tetapi dengan token. */
class MobileApiTest extends TestCase
{
    use RefreshDatabase;

    private User $user;

    protected function setUp(): void
    {
        parent::setUp();
        Http::fake();
        $this->user = User::factory()->create(['email' => 'hp@init.local', 'password' => 'rahasia-123'])->refresh();
    }

    private function token(): string
    {
        return $this->postJson('/api/v1/auth/login', ['email' => 'hp@init.local', 'password' => 'rahasia-123', 'device_name' => 'HP'])
            ->assertOk()->assertJsonPath('user.role', 'technician')->assertJsonMissingPath('user.password')->json('token');
    }

    private function fresh(): static
    {
        $this->app['auth']->forgetGuards();

        return $this;
    }

    public function test_token_opens_the_same_api_as_the_web(): void
    {
        $token = $this->token();
        $this->fresh()->getJson('/api/v1/overview')->assertUnauthorized();
        $this->fresh()->withToken($token)->getJson('/api/v1/overview')->assertOk()->assertJsonStructure(['nodes', 'incidents', 'services']);
        $this->fresh()->withToken($token)->postJson('/api/v1/simulation', [])->assertForbidden();

        $this->fresh()->withToken($token)->postJson('/api/v1/auth/logout')->assertOk();
        $this->fresh()->withToken($token)->getJson('/api/v1/overview')->assertUnauthorized();
    }

    public function test_wrong_password_is_logged_and_locked_after_five_tries(): void
    {
        foreach (range(1, 6) as $_) {
            $this->postJson('/api/v1/auth/login', ['email' => 'hp@init.local', 'password' => 'salah'])->assertUnprocessable();
        }
        $this->assertSame(5, SecurityEvent::where('type', 'LOGIN_FAILED')->count());
        $this->assertSame(1, SecurityEvent::where('type', 'LOGIN_LOCKED')->count());
        $this->postJson('/api/v1/auth/login', ['email' => 'hp@init.local', 'password' => 'rahasia-123'])->assertUnprocessable();
    }

    public function test_expired_token_and_password_change_end_access(): void
    {
        $token = $this->token();
        $this->travel(31)->days();
        $this->fresh()->withToken($token)->getJson('/api/v1/auth/me')->assertUnauthorized();
        $this->travelBack();
        $this->fresh()->withToken($token)->getJson('/api/v1/auth/me')->assertOk();

        $this->flushHeaders()->fresh()->actingAs($this->user)->from('/settings/password')->put('/settings/password', [
            'current_password' => 'rahasia-123', 'password' => 'baru-rahasia-456', 'password_confirmation' => 'baru-rahasia-456',
        ])->assertSessionHasNoErrors();
        $this->assertSame(0, $this->user->tokens()->count());
    }

    public function test_cloud_settings_use_https_and_the_real_client_ip(): void
    {
        config(['app.url' => 'https://init.example', 'init.trusted_proxies' => '*', 'cors.allowed_origins' => ['https://localhost']]);
        (new AppServiceProvider($this->app))->boot();
        $this->postJson('/api/v1/auth/login', ['email' => 'x@init.local', 'password' => 'salah'],
            ['X-Forwarded-For' => '1.2.3.4, 203.0.113.9:51000', 'X-Forwarded-Proto' => 'https'])
            ->assertUnprocessable()->assertHeader('Strict-Transport-Security');
        $this->assertSame('203.0.113.9', SecurityEvent::latest('id')->first()->ip);

        $this->getJson('/api/v1/overview', ['Origin' => 'https://localhost'])->assertHeader('Access-Control-Allow-Origin', 'https://localhost');
        $this->assertNotSame('https://jahat.example',
            $this->getJson('/api/v1/overview', ['Origin' => 'https://jahat.example'])->headers->get('Access-Control-Allow-Origin'));
        TrustProxies::flushState();
    }
}
