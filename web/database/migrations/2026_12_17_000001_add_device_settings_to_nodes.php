<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/** Hanya menambah kolom dengan nilai awal, jadi data dan kode versi lama tetap jalan. */
return new class extends Migration
{
    public function up(): void
    {
        Schema::table('nodes', function (Blueprint $t) {
            $t->float('humidity_min')->default(20);
            $t->float('humidity_max')->default(80);
            $t->smallInteger('sample_interval_s')->default(3);
        });
        Schema::table('telemetry', fn (Blueprint $t) => $t->boolean('edge_alarm')->nullable());
    }

    public function down(): void
    {
        Schema::table('telemetry', fn (Blueprint $t) => $t->dropColumn('edge_alarm'));
        Schema::table('nodes', fn (Blueprint $t) => $t->dropColumn(['humidity_min', 'humidity_max', 'sample_interval_s']));
    }
};
