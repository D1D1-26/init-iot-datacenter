<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

class Telemetry extends Model
{
    public const UPDATED_AT = null;

    protected $table = 'telemetry';

    protected $dateFormat = 'Y-m-d H:i:s.vP';

    protected $guarded = [];

    protected function casts(): array
    {
        return ['recorded_at' => 'datetime', 'is_buffered' => 'boolean'];
    }
}
