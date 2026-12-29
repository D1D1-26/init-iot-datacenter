<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Vite;
use Symfony\Component\HttpFoundation\Response;

class SecurityHeaders
{
    public function handle(Request $request, Closure $next): Response
    {
        // Hanya skrip milik halaman ini yang boleh jalan: skrip sisipan (XSS) tidak tahu nonce-nya
        $nonce = Vite::useCspNonce();
        $response = $next($request);
        $response->headers->set('X-Frame-Options', 'DENY');
        $response->headers->set('X-Content-Type-Options', 'nosniff');
        $response->headers->set('Referrer-Policy', 'same-origin');
        $response->headers->set('Permissions-Policy', 'camera=(), microphone=(), geolocation=()');
        $csp = "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'";
        if (! Vite::isRunningHot()) { // server pengembangan Vite memakai alamat lain
            $csp .= "; default-src 'self'; script-src 'self' 'nonce-$nonce'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:";
        }
        $response->headers->set('Content-Security-Policy', $csp);
        if ($request->isSecure()) {
            $response->headers->set('Strict-Transport-Security', 'max-age=31536000');
        }
        header_remove('X-Powered-By');

        return $response;
    }
}
