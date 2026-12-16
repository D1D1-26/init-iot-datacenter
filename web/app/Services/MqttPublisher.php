<?php

namespace App\Services;

use App\Models\Node;
use Illuminate\Support\Str;
use PhpMqtt\Client\ConnectionSettings;
use PhpMqtt\Client\MqttClient;

class MqttPublisher
{
    public static function client(string $clientId): MqttClient
    {
        return new MqttClient(config('init.mqtt.host'), config('init.mqtt.port'), $clientId);
    }

    public static function settings(): ConnectionSettings
    {
        return (new ConnectionSettings)
            ->setUsername(config('init.mqtt.username'))->setPassword(config('init.mqtt.password'))
            ->setConnectTimeout(2)->setSocketTimeout(5)->setKeepAliveInterval(20);
    }

    public static function simCommand(Node $node): string
    {
        $config = $node->sim_config ?? ['scenario' => 'normal', 'params' => []];

        return json_encode(['type' => 'sim', 'scenario' => $config['scenario'], 'params' => (object) ($config['params'] ?? [])]);
    }

    /** Mengirim skenario ke node simulasi dari permintaan web (koneksi singkat). */
    public function sendSimulation(iterable $nodes): void
    {
        $mqtt = self::client('init-web-'.Str::lower(Str::random(8)));
        $mqtt->connect(self::settings(), true);
        foreach ($nodes as $node) {
            $mqtt->publish("init/nodes/{$node->node_id}/command", self::simCommand($node), 1);
        }
        $mqtt->loop(true, true, 2);
        $mqtt->disconnect();
    }
}
