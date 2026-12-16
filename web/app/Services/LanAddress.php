<?php

namespace App\Services;

/** Mencari alamat IP laptop di jaringan Wi-Fi, untuk QR rak dan pengaturan ESP32. */
class LanAddress
{
    public static function detect(): string
    {
        // Socket UDP tidak mengirim paket apa pun; hanya menanyakan rute keluar ke sistem operasi
        $socket = @stream_socket_client('udp://10.255.255.255:9', $errno, $error, 1);
        $name = $socket ? stream_socket_get_name($socket, false) : false;

        return $name ? explode(':', $name)[0] : '127.0.0.1';
    }
}
