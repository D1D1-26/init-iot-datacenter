<?php

namespace App\Providers;

use App\Models\SecurityEvent;
use App\Models\User;
use Illuminate\Auth\Events\Failed;
use Illuminate\Auth\Events\Lockout;
use Illuminate\Cache\RateLimiting\Limit;
use Illuminate\Http\Middleware\TrustProxies;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Event;
use Illuminate\Support\Facades\Gate;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\Facades\URL;
use Illuminate\Support\ServiceProvider;

class AppServiceProvider extends ServiceProvider
{
    public function boot(): void
    {
        // Di cloud, HTTPS berakhir di proxy Azure. Di laptop kedua pengaturan ini tidak aktif.
        if ($proxies = config('init.trusted_proxies')) {
            TrustProxies::at($proxies);
            TrustProxies::withHeaders(Request::HEADER_X_FORWARDED_FOR | Request::HEADER_X_FORWARDED_PROTO);
        }
        if (str_starts_with((string) config('app.url'), 'https://')) {
            URL::forceScheme('https');
        }

        // Banyak node bisa memakai satu alamat internet, jadi jatahnya per node, dengan batas atas per alamat
        RateLimiter::for('device', fn (Request $r) => [
            Limit::perMinute(120)->by('node|'.$r->ip().'|'.$r->header('X-Node-Id')),
            Limit::perMinute(1200)->by('ip|'.$r->ip()),
        ]);

        Gate::define('admin', fn (User $user) => $user->isAdmin());

        Event::listen(fn (Failed $e) => $this->logLogin('LOGIN_FAILED', 'Email atau password salah', $e->credentials['email'] ?? null));
        Event::listen(fn (Lockout $e) => $this->logLogin('LOGIN_LOCKED', 'Dikunci sementara setelah 5 kali gagal', $e->request->input('email')));
    }

    private function logLogin(string $type, string $detail, mixed $email): void
    {
        SecurityEvent::create([
            'type' => $type, 'ip' => request()->ip(), 'topic' => 'web', 'detail' => $detail,
            'username' => is_string($email) ? mb_substr($email, 0, 100) : null,
        ]);
    }
}
