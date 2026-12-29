<?php

namespace App\Http\Controllers;

use App\Models\Node;
use App\Services\LanAddress;
use BaconQrCode\Renderer\Image\SvgImageBackEnd;
use BaconQrCode\Renderer\ImageRenderer;
use BaconQrCode\Renderer\RendererStyle\RendererStyle;
use BaconQrCode\Writer;
use Illuminate\Http\Response as HttpResponse;
use Inertia\Inertia;
use Inertia\Response;

/** Halaman web. Datanya diambil browser dari /api/v1 (lihat NocApiController). */
class NocController extends Controller
{
    public function overview(): Response
    {
        return Inertia::render('dashboard');
    }

    public function telemetry(): Response
    {
        return Inertia::render('noc/telemetry');
    }

    public function incidents(): Response
    {
        return Inertia::render('noc/incidents');
    }

    public function nodes(): Response
    {
        return Inertia::render('noc/nodes', [
            'broker' => ['host' => config('init.mqtt.public_host') ?: LanAddress::detect(), 'port' => config('init.mqtt.tls_port')],
            'profiles' => config('init.cooling_profiles'),
        ]);
    }

    public function simulator(): Response
    {
        return Inertia::render('noc/simulator');
    }

    public function security(): Response
    {
        return Inertia::render('noc/security');
    }

    /** Halaman yang dibuka teknisi setelah memindai QR di rak. */
    public function rack(Node $node): Response
    {
        return Inertia::render('noc/rack', ['nodeId' => $node->node_id]);
    }

    public function qr(Node $node): HttpResponse
    {
        // Di cloud alamatnya tetap (APP_URL). Di laptop, HP memakai IP Wi-Fi laptop.
        $base = str_starts_with((string) config('app.url'), 'https://')
            ? rtrim(config('app.url'), '/')
            : sprintf('http://%s:%d', LanAddress::detect(), config('init.public_port'));
        $url = "$base/rak/{$node->node_id}";
        $svg = (new Writer(new ImageRenderer(new RendererStyle(320, 2), new SvgImageBackEnd)))->writeString($url);

        return response($svg, 200, ['Content-Type' => 'image/svg+xml', 'Cache-Control' => 'no-store']);
    }
}
