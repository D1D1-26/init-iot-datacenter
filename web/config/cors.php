<?php

// Hanya perlu untuk aplikasi yang berjalan di browser atau WebView dari alamat lain.
// Aplikasi mobile native tidak memakai CORS. Login selalu lewat token, jadi cookie tidak diizinkan.
return [
    'paths' => ['api/*'],
    'allowed_methods' => ['GET', 'POST', 'PATCH'],
    'allowed_origins' => array_values(array_filter(explode(',', env('CORS_ALLOWED_ORIGINS', '')))),
    'allowed_origins_patterns' => [],
    'allowed_headers' => ['Accept', 'Authorization', 'Content-Type'],
    'exposed_headers' => [],
    'max_age' => 3600,
    'supports_credentials' => false,
];
