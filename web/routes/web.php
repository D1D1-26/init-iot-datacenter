<?php

use App\Http\Controllers\NocController;
use Illuminate\Support\Facades\Route;

Route::redirect('/', '/dashboard')->name('home');

Route::middleware('auth')->group(function () {
    Route::get('dashboard', [NocController::class, 'overview'])->name('dashboard');
    Route::get('telemetri', [NocController::class, 'telemetry'])->name('telemetry');
    Route::get('insiden', [NocController::class, 'incidents'])->name('incidents');
    Route::get('rak/{node}', [NocController::class, 'rack'])->name('rack');
    Route::get('rak/{node}/qr.svg', [NocController::class, 'qr'])->name('rack.qr');

    Route::middleware('can:admin')->group(function () {
        Route::get('node', [NocController::class, 'nodes'])->name('nodes');
        Route::get('simulator', [NocController::class, 'simulator'])->name('simulator');
        Route::get('keamanan', [NocController::class, 'security'])->name('security');
    });
});

require __DIR__.'/settings.php';
require __DIR__.'/auth.php';
