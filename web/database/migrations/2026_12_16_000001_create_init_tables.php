<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('users', fn (Blueprint $t) => $t->string('role', 20)->default('technician'));

        Schema::create('nodes', function (Blueprint $t) {
            $t->id();
            $t->string('node_id', 64)->unique();
            $t->string('name');
            $t->string('building_id', 64);
            $t->string('department_room', 64);
            $t->string('server_tier_role', 64);
            $t->string('cooling_profile', 64);
            $t->boolean('is_simulated')->default(false);
            $t->boolean('is_active')->default(true);
            $t->string('api_key_hash', 64);
            $t->float('temp_limit_c')->default(27);
            $t->float('volt_min')->default(205);
            $t->float('volt_max')->default(240);
            $t->float('power_limit_w')->nullable();
            $t->string('status', 16)->default('PENDING');
            $t->string('label', 40)->nullable();
            $t->jsonb('latest')->nullable();
            $t->jsonb('sim_config')->nullable();
            $t->timestampTz('last_recorded_at', 3)->nullable();
            $t->timestampTz('last_seen_at', 3)->nullable();
            $t->timestampTz('model_trained_at')->nullable();
            $t->timestampsTz();
        });

        Schema::create('telemetry', function (Blueprint $t) {
            $t->id();
            $t->foreignId('node_id')->constrained()->cascadeOnDelete();
            $t->timestampTz('recorded_at', 3);
            $t->boolean('is_buffered')->default(false);
            $t->unsignedBigInteger('seq')->nullable();
            foreach (['temp_inlet_c', 'temp_outlet_c', 'humidity_inlet_rh', 'dew_point_c', 'thermal_roc_c_min',
                'ac_voltage_rms', 'ac_current_rms', 'active_power_w', 'apparent_power_va', 'power_factor',
                'ac_frequency_hz', 'energy_total_kwh', 'voltage_roc_v_s', 'anomaly_score'] as $column) {
                $t->float($column)->nullable();
            }
            $t->string('sensor_status', 16)->nullable();
            $t->smallInteger('wifi_rssi_dbm')->nullable();
            $t->string('status', 16)->nullable();
            $t->string('label', 40)->nullable();
            $t->timestampTz('created_at')->nullable();
            $t->unique(['node_id', 'recorded_at']);     // data susulan yang terkirim dua kali diabaikan
            $t->index('recorded_at');
        });

        Schema::create('incidents', function (Blueprint $t) {
            $t->id();
            $t->foreignId('node_id')->constrained()->cascadeOnDelete();
            $t->string('family', 20);
            $t->string('type', 40);
            $t->string('severity', 16);
            $t->string('status', 16)->default('open');
            $t->string('layer', 60)->nullable();
            $t->string('root_cause', 120)->nullable();
            $t->jsonb('reasons')->nullable();
            $t->text('recommendation')->nullable();
            $t->float('score')->nullable();
            $t->float('time_to_critical_min')->nullable();
            $t->boolean('is_backfill')->default(false);
            $t->timestampTz('opened_at', 3);
            $t->timestampTz('last_seen_at', 3);
            $t->timestampTz('cleared_at', 3)->nullable();
            $t->foreignId('acknowledged_by')->nullable()->constrained('users')->nullOnDelete();
            $t->timestampTz('acknowledged_at')->nullable();
            $t->timestampTz('resolved_at')->nullable();
            $t->string('feedback', 16)->nullable();     // valid | false_alarm, label untuk evaluasi lapangan
            $t->foreignId('feedback_by')->nullable()->constrained('users')->nullOnDelete();
            $t->text('note')->nullable();
            $t->timestampsTz();
            $t->index(['node_id', 'family', 'cleared_at']);
            $t->index('opened_at');
        });

        Schema::create('security_events', function (Blueprint $t) {
            $t->id();
            $t->string('type', 40);
            $t->string('ip', 45)->nullable();
            $t->string('client_id')->nullable();
            $t->string('username')->nullable();
            $t->string('topic')->nullable();
            $t->string('detail')->nullable();
            $t->timestampTz('created_at')->nullable()->index();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('security_events');
        Schema::dropIfExists('incidents');
        Schema::dropIfExists('telemetry');
        Schema::dropIfExists('nodes');
        Schema::table('users', fn (Blueprint $t) => $t->dropColumn('role'));
    }
};
