<?php

return [
    'ai' => [
        'url' => env('AI_URL', 'http://127.0.0.1:8001'),
        'token' => env('AI_TOKEN'),
        'timeout' => 4,
    ],
    'mqtt' => [
        'host' => env('MQTT_HOST', '127.0.0.1'),
        'port' => (int) env('MQTT_PORT', 1883),
        'tls_port' => (int) env('MQTT_TLS_PORT', 8883),
        'username' => env('MQTT_USERNAME', 'init-backend'),
        'password' => env('MQTT_PASSWORD'),
        'public_host' => env('MQTT_PUBLIC_HOST'), // alamat broker untuk ESP32; kosong = IP laptop
    ],

    // Profil pendingin menentukan laju naik suhu (°C/menit) yang sudah dianggap tidak wajar.
    // Ruang PAC suhunya stabil; AC split naik turun mengikuti kompresor; tanpa AC mengikuti cuaca.
    'cooling_profiles' => [
        'PAC_24H' => ['name' => 'AC presisi (PAC) 24 jam', 'roc_warn' => 0.8],
        'AC_SPLIT' => ['name' => 'AC split biasa', 'roc_warn' => 1.2],
        'NO_AC' => ['name' => 'Tanpa AC', 'roc_warn' => 2.0],
    ],

    'offline_after' => 15,       // batas paling cepat; node dengan interval panjang mendapat waktu lebih lama
    'clear_after' => 15,         // detik normal sampai insiden dianggap selesai
    'max_clock_drift' => 120,    // detik selisih jam yang masih diterima (anti-replay)
    'max_backfill_days' => 7,
    'trusted_proxies' => env('TRUSTED_PROXIES'), // '*' di belakang Azure App Service
    'public_port' => (int) env('INIT_PUBLIC_PORT', 8000),
];
