<?php

namespace App\Console\Commands;

use App\Models\Node;
use App\Models\User;
use Illuminate\Console\Command;
use PDO;
use PDOException;

/** Menyiapkan database, akun demo, 1 node asli, dan 3 node simulasi. Aman dijalankan berulang. */
class InitSetup extends Command
{
    protected $signature = 'init:setup';

    protected $description = 'Menyiapkan database, akun, dan 4 node demo';

    private const NODES = [
        ['INIT-NODE-01', 'Server Utama (ESP32)', 'BLDG-MAIN-01', 'NETWORK_ROOM', 'CORE_SERVER', 'PAC_24H', false],
        ['INIT-NODE-02', 'Server Core B', 'BLDG-MAIN-01', 'DATA_CENTER', 'CORE_SERVER', 'PAC_24H', true],
        ['INIT-NODE-03', 'Server Distribusi Akademik', 'BLDG-B-02', 'RUANG_AKADEMIK', 'DISTRIBUTION_SERVER', 'AC_SPLIT', true],
        ['INIT-NODE-04', 'Server Distribusi Laboratorium', 'BLDG-C-03', 'LAB_KOMPUTER', 'DISTRIBUTION_SERVER', 'AC_SPLIT', true],
    ];

    private const USERS = [
        ['Admin NOC', 'admin@init.local', 'admin', 'INIT_ADMIN_PASSWORD'],
        ['Teknisi', 'teknisi@init.local', 'technician', 'INIT_TECH_PASSWORD'],
    ];

    public function handle(): int
    {
        if (! $this->createDatabase()) {
            return self::FAILURE;
        }
        $this->call('migrate', ['--force' => true]);

        foreach (self::USERS as [$name, $email, $role, $key]) {
            if (User::where('email', $email)->exists()) {
                continue;
            }
            if (! $password = env($key)) {
                $this->error("$key belum ada di web/.env");

                return self::FAILURE;
            }
            (new User)->forceFill(compact('name', 'email', 'password', 'role') + ['email_verified_at' => now()])->save();
            $this->info("Akun $email dibuat. Password ada di web/.env ($key).");
        }

        // Di cloud, kunci node sudah dibuat di Key Vault dan diberikan lewat env. Tidak ada file yang ditulis.
        $given = collect(json_decode(env('INIT_NODE_CREDENTIALS') ?: '[]', true))->pluck('api_key', 'node_id');
        $simPath = base_path('../simulator/credentials.json');
        $sim = is_file($simPath) ? json_decode(file_get_contents($simPath), true) : [];
        foreach (self::NODES as [$id, $name, $building, $room, $tier, $cooling, $simulated]) {
            if (Node::where('node_id', $id)->exists()) {
                continue;
            }
            $node = new Node([
                'node_id' => $id, 'name' => $name, 'building_id' => $building, 'department_room' => $room,
                'server_tier_role' => $tier, 'cooling_profile' => $cooling, 'is_simulated' => $simulated,
                'sim_config' => $simulated ? ['scenario' => 'normal', 'params' => []] : null,
                'model_trained_at' => $simulated ? now() : null,
            ]);
            $entry = ['node_id' => $id, 'api_key' => $node->issueKey($given[$id] ?? null)];
            $node->save();
            if ($given->isNotEmpty()) {
                $this->info("Node $id dibuat dengan kunci dari env");

                continue;
            }
            if ($simulated) {
                $sim = [...array_filter($sim, fn ($c) => $c['node_id'] !== $id), $entry];
            } else {
                file_put_contents(base_path('../firmware/credentials.json'), json_encode($entry, JSON_PRETTY_PRINT));
            }
            $this->info("Node $id dibuat");
        }
        if ($given->isEmpty()) {
            file_put_contents($simPath, json_encode(array_values($sim), JSON_PRETTY_PRINT));
        }

        return self::SUCCESS;
    }

    /**
     * Aplikasi memakai akun PostgreSQL sendiri (init_app) tanpa hak superuser.
     * Password "postgres" hanya dibutuhkan sekali di sini, lewat env PG_ADMIN_PASSWORD, dan tidak disimpan.
     */
    private function createDatabase(): bool
    {
        $c = config('database.connections.pgsql');
        $dsn = fn (string $db) => "pgsql:host={$c['host']};port={$c['port']};dbname=$db";
        try {
            new PDO($dsn($c['database']), $c['username'], $c['password'], [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);

            return true;
        } catch (PDOException) {
            if (! $admin = getenv('PG_ADMIN_PASSWORD')) {
                $this->error('Database belum siap. Isi env PG_ADMIN_PASSWORD dengan password akun postgres, lalu ulangi.');

                return false;
            }
        }
        $pdo = new PDO($dsn('postgres'), 'postgres', $admin, [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
        $name = fn (string $v) => '"'.str_replace('"', '""', $v).'"';
        $has = function (string $sql, string $value) use ($pdo) {
            $q = $pdo->prepare($sql);
            $q->execute([$value]);

            return (bool) $q->fetchColumn();
        };
        $verb = $has('select 1 from pg_roles where rolname = ?', $c['username']) ? 'alter' : 'create';
        $pdo->exec("$verb role {$name($c['username'])} login nosuperuser nocreatedb nocreaterole password {$pdo->quote($c['password'])}");
        if (! $has('select 1 from pg_database where datname = ?', $c['database'])) {
            $pdo->exec("create database {$name($c['database'])} owner {$name($c['username'])}");
        }
        $this->info("Database {$c['database']} dan akun {$c['username']} siap");

        return true;
    }
}
