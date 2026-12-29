import { cn } from '@/lib/utils';
import type { Family, NocNode } from '@/types/noc';
import { BatteryCharging, BatteryFull, Server, Wind, X, Zap } from 'lucide-react';
import { num } from './format';

type Tone = 'ok' | 'warn' | 'crit' | 'off';

const BOX: Record<Tone, string> = {
    ok: 'border-good text-good-ink bg-good-soft',
    warn: 'border-warn text-warn-ink bg-warn-soft',
    crit: 'border-crit text-white bg-crit',
    off: 'border-input text-muted-foreground bg-muted',
};
const WIRE: Record<Tone, string> = { ok: 'bg-good', warn: 'bg-warn', crit: 'bg-crit', off: 'bg-input' };

/**
 * Diagram satu garis jalur daya rak: PLN -> UPS -> Server -> Udara.
 * Titik yang bermasalah langsung terlihat, jadi operator tahu harus mengecek listrik, server, atau AC.
 */
export function PowerPath({ node, large = false }: { node: NocNode; large?: boolean }) {
    const r = node.latest;
    const dead = node.status === 'OFFLINE' || node.status === 'PENDING' || !r;
    const tone = (...families: Family[]): Tone => {
        if (dead) return 'off';
        const hit = r.findings.find((f) => families.includes(f.family));
        return hit ? (hit.severity === 'CRITICAL' ? 'crit' : 'warn') : 'ok';
    };
    const blackout = !dead && r.blackout;
    const unread = !dead && r.sensor_status === 'NOT_DETECTED';
    const power: Tone = unread ? 'off' : tone('power');
    const server: Tone = unread ? 'off' : tone('server');
    const air: Tone = !dead && r.temp_inlet_c === null ? 'off' : tone('thermal', 'humidity');
    const UpsIcon = blackout ? BatteryCharging : BatteryFull;

    const stops = [
        { name: 'PLN', icon: Zap, tone: power, value: dead ? '–' : blackout ? '0 V' : `${num(r.ac_voltage_rms, 1)} V` },
        {
            name: 'UPS',
            icon: UpsIcon,
            tone: blackout ? ('warn' as Tone) : unread ? ('off' as Tone) : dead ? 'off' : 'ok',
            value: dead || unread ? '–' : blackout ? 'Baterai' : 'Siaga',
        },
        { name: 'Server', icon: Server, tone: server, value: dead ? '–' : blackout ? 'Dari UPS' : `${num(r.active_power_w)} W` },
        { name: 'Udara', icon: Wind, tone: air, value: dead ? '–' : `${num(r.temp_inlet_c, 1)} °C` },
    ];
    const summary = stops.map((s) => `${s.name} ${s.value}`).join(', ');

    return (
        <div role="img" aria-label={`Jalur daya: ${summary}`} className="grid grid-cols-4">
            {stops.map(({ name, icon: Icon, tone: t, value }, i) => (
                <div key={name} className="relative flex min-w-0 flex-col items-center text-center">
                    {i > 0 && (
                        <div className={cn('absolute right-1/2 h-0.5 w-full', large ? 'top-7' : 'top-5')}>
                            {i === 1 && blackout ? (
                                <div className="text-crit relative flex h-full items-center justify-center">
                                    <span className="bg-crit absolute left-0 h-0.5 w-[38%]" />
                                    <span className="bg-crit absolute right-0 h-0.5 w-[38%] opacity-30" />
                                    <X className="size-5" strokeWidth={3} />
                                </div>
                            ) : (
                                <div className={cn('h-full', WIRE[stops[i - 1].tone === 'off' ? 'off' : i === 3 ? t : 'ok'])} />
                            )}
                        </div>
                    )}
                    <span
                        className={cn(
                            'relative z-10 flex items-center justify-center rounded-md border-2 transition-colors',
                            large ? 'size-14' : 'size-10',
                            BOX[t],
                        )}
                    >
                        <Icon className={large ? 'size-7' : 'size-5'} />
                    </span>
                    <span className="text-muted-foreground mt-1.5 text-xs">{name}</span>
                    <span className={cn('font-display leading-tight font-semibold whitespace-nowrap tabular-nums', large ? 'text-2xl' : 'text-lg')}>
                        {value}
                    </span>
                </div>
            ))}
        </div>
    );
}
