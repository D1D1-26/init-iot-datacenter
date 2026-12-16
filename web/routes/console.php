<?php

use Illuminate\Support\Facades\Schedule;

Schedule::command('telemetry:prune')->daily();
