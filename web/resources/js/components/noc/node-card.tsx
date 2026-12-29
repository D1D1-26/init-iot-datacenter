import { cn } from '@/lib/utils';
import type { NocNode } from '@/types/noc';
import { Link } from '@inertiajs/react';
import { clock, labelText, num } from './format';
import { SimTag } from './page-header';
import { PowerPath } from './power-path';
import { StatusChip } from './status-chip';

export function NodeCard({ node }: { node: NocNode }) {
    const r = node.latest;
    const finding = r?.findings[0];
    const live = node.status !== 'OFFLINE' && node.status !== 'PENDING';
    const ttc = live && node.status !== 'NORMAL' ? r?.time_to_critical_min : null;

    return (
        <article
            className={cn(
                'bg-card relative flex flex-col gap-4 rounded-md border p-4 transition-colors',
                node.status === 'CRITICAL' && 'border-crit ring-crit ring-1',
                node.status === 'WARNING' && 'border-warn ring-warn ring-1',
            )}
        >
            <header className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                    <h3 className="text-lg leading-snug font-semibold">
                        <Link href={`/rak/${node.node_id}`} className="after:absolute after:inset-0 hover:underline">
                            {node.name}
                        </Link>
                    </h3>
                    <p className="text-muted-foreground flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                        {node.node_id}
                        {node.is_simulated && <SimTag />}
                    </p>
                </div>
                <StatusChip status={node.status} />
            </header>

            <PowerPath node={node} />

            <div className="min-h-11 text-sm leading-snug">
                <p className="text-base font-semibold">{labelText(node.status === 'PENDING' ? null : node.label)}</p>
                <p className="text-muted-foreground">
                    {live && finding
                        ? finding.reasons[0]
                        : live
                          ? r?.ai_down
                              ? 'AI tidak menjawab. Batas pasti tetap dijaga server.'
                              : r?.model_ready
                                ? 'AI membandingkan data dengan kebiasaan rak ini.'
                                : 'Model AI belum dilatih. Batas pasti tetap dijaga.'
                          : node.last_seen_at
                            ? `Data terakhir pukul ${clock(node.last_seen_at)}.`
                            : 'Menunggu data pertama dari node.'}
                </p>
                {ttc !== null && ttc !== undefined && ttc > 0 && (
                    <p className="text-crit-ink font-semibold">Melewati batas suhu dalam ±{num(ttc, 1)} menit.</p>
                )}
            </div>

            <dl className="text-muted-foreground mt-auto grid grid-cols-4 border-t pt-3 text-center text-xs">
                {[
                    ['Arus', `${num(live ? r?.ac_current_rms : null, 2)} A`],
                    ['Outlet', `${num(live ? r?.temp_outlet_c : null, 1)} °C`],
                    ['Lembap', `${num(live ? r?.humidity_inlet_rh : null)} %`],
                    ['Skor AI', num(live ? r?.anomaly_score : null)],
                ].map(([k, v]) => (
                    <div key={k}>
                        <dt>{k}</dt>
                        <dd className="text-foreground text-sm font-semibold tabular-nums">{v}</dd>
                    </div>
                ))}
            </dl>
        </article>
    );
}
