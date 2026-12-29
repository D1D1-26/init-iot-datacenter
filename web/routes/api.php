<?php

use App\Http\Controllers\Api\AuthTokenController;
use App\Http\Controllers\Api\DeviceTelemetryController;
use App\Http\Controllers\Api\NocApiController;
use Illuminate\Support\Facades\Route;

// Jalur HTTP cadangan untuk perangkat. Jalur utama adalah MQTT.
Route::prefix('v1')->middleware('throttle:device')->group(function () {
    Route::post('telemetry', [DeviceTelemetryController::class, 'store']);
    Route::post('telemetry/batch', [DeviceTelemetryController::class, 'batch']);
    Route::get('nodes/{nodeId}/config', [DeviceTelemetryController::class, 'config']);
});

// Aplikasi mobile: tukar email dan password dengan token Bearer
Route::prefix('v1/auth')->controller(AuthTokenController::class)->group(function () {
    Route::post('login', 'login')->middleware('throttle:20,1');
    Route::middleware(['auth:sanctum', 'throttle:60,1'])->group(function () {
        Route::get('me', 'me');
        Route::post('logout', 'logout');
    });
});

// REST API dashboard. Web memakai sesi login dan CSRF, mobile memakai token Bearer.
Route::prefix('v1')->middleware(['auth:sanctum', 'throttle:600,1'])->controller(NocApiController::class)->group(function () {
    Route::get('overview', 'overview');
    Route::get('nodes', 'nodes');
    Route::get('nodes/{node}', 'show');
    Route::get('nodes/{node}/telemetry', 'telemetry');
    Route::get('comparison', 'comparison');
    Route::get('incidents', 'incidents');
    Route::post('incidents/{incident}/acknowledge', 'acknowledge');
    Route::post('incidents/{incident}/resolve', 'resolve');
    Route::post('incidents/{incident}/feedback', 'feedback');

    Route::middleware('can:admin')->group(function () {
        Route::post('nodes', 'store');
        Route::patch('nodes/{node}', 'update');
        Route::delete('nodes/{node}', 'destroy');
        Route::post('nodes/{node}/key', 'rotateKey');
        Route::post('nodes/{node}/train', 'train');
        Route::post('simulation', 'simulate');
        Route::get('security-events', 'securityEvents');
    });
});
