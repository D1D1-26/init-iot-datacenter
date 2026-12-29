<?php

return [
    'array' => 'Format :attribute salah.',
    'between' => ['numeric' => ':attribute harus antara :min dan :max.'],
    'confirmed' => 'Konfirmasi :attribute tidak cocok.',
    'current_password' => 'Password sekarang salah.',
    'email' => 'Format email salah.',
    'in' => 'Pilihan :attribute tidak dikenal.',
    'integer' => ':attribute harus bilangan bulat.',
    'max' => ['string' => ':attribute paling panjang :max karakter.', 'array' => ':attribute paling banyak :max.'],
    'min' => ['string' => ':attribute paling pendek :min karakter.'],
    'numeric' => ':attribute harus angka.',
    'regex' => 'Format :attribute salah.',
    'required' => ':attribute wajib diisi.',
    'string' => ':attribute harus teks.',
    'unique' => ':attribute sudah dipakai.',

    'attributes' => [
        'name' => 'Nama', 'node_id' => 'Node ID', 'building_id' => 'Gedung', 'department_room' => 'Ruangan',
        'server_tier_role' => 'Peran server', 'cooling_profile' => 'Pendingin', 'temp_limit_c' => 'Batas suhu',
        'humidity_min' => 'Kelembapan minimum', 'humidity_max' => 'Kelembapan maksimum', 'sample_interval_s' => 'Interval kirim',
        'volt_min' => 'Tegangan minimum', 'volt_max' => 'Tegangan maksimum', 'power_limit_w' => 'Batas daya',
        'password' => 'Password', 'note' => 'Catatan', 'email' => 'Email',
    ],
];
