<?php

namespace App\Console\Commands;

use App\Models\Node;
use App\Services\AiClient;
use App\Services\MqttPublisher;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use Throwable;

/** Memeriksa semua sambungan dari tempat perintah ini dijalankan (laptop, VM, atau App Service). */
class InitCheck extends Command
{
    protected $signature = 'init:check';

    protected $description = 'Memeriksa database, broker MQTT, mesin AI, penerima, dan kondisi node';

    public function handle(AiClient $ai): int
    {
        $ok = $this->check('Database', function () {
            $row = DB::selectOne("select current_database() db, current_setting('TimeZone') tz");

            return "{$row->db}, zona waktu {$row->tz}";
        });
        $ok = $this->check('Broker MQTT', function () {
            $mqtt = MqttPublisher::client('init-check-'.Str::lower(Str::random(8)));
            $mqtt->connect(MqttPublisher::settings(), true);
            $mqtt->disconnect();

            return config('init.mqtt.host').':'.config('init.mqtt.port');
        }) && $ok;
        $ok = $this->check('Mesin AI', fn () => $ai->healthy() ? config('init.ai.url') : throw new \RuntimeException('tidak menjawab')) && $ok;
        $ok = $this->check('Penerima', function () {
            $age = time() - (int) Cache::get('init.listener', 0);

            return $age < 10 ? "aktif $age detik lalu" : throw new \RuntimeException('tidak aktif');
        }) && $ok;
        $this->check('Node', fn () => Node::orderBy('node_id')->get()->map(fn (Node $n) => "$n->node_id $n->status")->implode(', '));

        return $ok ? self::SUCCESS : self::FAILURE;
    }

    private function check(string $name, callable $work): bool
    {
        try {
            $this->line(sprintf('[OK]    %-12s %s', $name, $work()));

            return true;
        } catch (Throwable $e) {
            $this->line(sprintf('[GAGAL] %-12s %s', $name, Str::limit($e->getMessage(), 160)));

            return false;
        }
    }
}
