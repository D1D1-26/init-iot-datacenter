<?php

use Illuminate\Cookie\Middleware\EncryptCookies;
use Illuminate\Foundation\Http\Middleware\ValidateCsrfToken;
use Laravel\Sanctum\Sanctum;

return [
    // Permintaan dari halaman web sendiri (origin sama) memakai sesi dan CSRF. Selain itu wajib token Bearer.
    'stateful' => array_filter(explode(',', env('SANCTUM_STATEFUL_DOMAINS', ltrim(Sanctum::currentRequestHost(), ',')))),

    'guard' => ['web'],

    'expiration' => 60 * 24 * 30, // menit

    'token_prefix' => 'init_',

    'middleware' => [
        'authenticate_session' => null,
        'encrypt_cookies' => EncryptCookies::class,
        'validate_csrf_token' => ValidateCsrfToken::class,
    ],
];
