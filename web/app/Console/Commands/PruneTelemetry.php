<?php

namespace App\Console\Commands;

use App\Models\SecurityEvent;
use App\Models\Telemetry;
use Illuminate\Console\Command;

class PruneTelemetry extends Command
{
    protected $signature = 'telemetry:prune {--days=30}';

    protected $description = 'Menghapus telemetri dan log keamanan yang lebih tua dari N hari';

    public function handle(): int
    {
        $limit = now()->subDays(max(1, (int) $this->option('days')));
        $this->info(Telemetry::where('recorded_at', '<', $limit)->delete().' baris telemetri dihapus');
        $this->info(SecurityEvent::where('created_at', '<', $limit)->delete().' log keamanan dihapus');

        return self::SUCCESS;
    }
}
