import { clock, duration, labelText } from '@/components/noc/format';
import { IncidentItem } from '@/components/noc/incident-item';
import { NodeCard } from '@/components/noc/node-card';
import { PollError } from '@/components/noc/page-header';
import { Skeleton } from '@/components/ui/skeleton';
import { usePoll } from '@/hooks/use-poll';
import AppLayout from '@/layouts/app-layout';
import { cn } from '@/lib/utils';
import type { Incident, NocNode } from '@/types/noc';
import { Head, Link } from '@inertiajs/react';

interface Overview {
    server_time: string;
    services: { mqtt: boolean; ai: boolean };
    nodes: NocNode[];
    incidents: Incident[];
}

/** Satu kalimat yang menjawab "apa yang terjadi sekarang?" */
function headline(nodes: NocNode[], incidents: Incident[]) {
    const count = (s: string) => nodes.filter((n) => n.status === s).length;
    const top = incidents[0];
    if (top) {
        const same = incidents.filter((i) => i.type === top.type);
        return {
            tone: top.severity === 'CRITICAL' ? ('crit' as const) : ('warn' as const),
            title: labelText(top.type),
            detail: `${same.length > 1 ? `${same.length} node` : top.node.name}, berlangsung ${duration(top.opened_at)}.`,
        };
    }
    const quiet = count('OFFLINE') + count('PENDING');
    return {
        tone: 'good' as const,
        title: count('NORMAL') === 0 ? 'Belum ada node yang mengirim data' : `${count('NORMAL')} node berjalan normal`,
        detail: quiet ? `${quiet} node lain belum mengirim data.` : 'Listrik, suhu, dan server dalam batas aman.',
    };
}

const TONES = { good: 'bg-good-soft text-good-ink', warn: 'bg-warn-soft text-warn-ink', crit: 'bg-crit text-white' };

export default function Dashboard() {
    const { data, error, refresh } = usePoll<Overview>('overview', 2000);
    const head = data && headline(data.nodes, data.incidents);

    return (
        <AppLayout breadcrumbs={[{ title: 'Ringkasan', href: '/dashboard' }]}>
            <Head title="Ringkasan" />
            <div className="flex flex-col gap-5 p-4 md:p-6">
                <PollError message={error} />
                {!data || !head ? (
                    <div className="grid gap-4 lg:grid-cols-2" aria-busy="true">
                        <Skeleton className="h-24 lg:col-span-2" />
                        {[1, 2, 3, 4].map((i) => (
                            <Skeleton key={i} className="h-72" />
                        ))}
                    </div>
                ) : (
                    <>
                        <section className={cn('flex flex-wrap items-end justify-between gap-x-8 gap-y-2 rounded-md px-5 py-4', TONES[head.tone])}>
                            <div>
                                <h1 aria-live="polite" className="font-display text-4xl leading-none font-semibold text-balance">
                                    {head.title}
                                </h1>
                                <p className="mt-2 text-lg leading-snug">{head.detail}</p>
                            </div>
                            <p className="text-sm tabular-nums">
                                Pukul {clock(data.server_time)}. MQTT {data.services.mqtt ? 'aktif' : 'MATI'}, AI{' '}
                                {data.services.ai ? 'aktif' : 'MATI'}.
                            </p>
                        </section>

                        <div className={cn('grid items-start gap-5', data.incidents.length > 0 && 'xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]')}>
                            <section
                                aria-label="Semua node"
                                className="grid [grid-template-columns:repeat(auto-fill,minmax(min(100%,19rem),1fr))] gap-4"
                            >
                                {data.nodes.map((n) => (
                                    <NodeCard key={n.node_id} node={n} />
                                ))}
                            </section>
                            {data.incidents.length > 0 && (
                                <section aria-labelledby="aktif" className="flex flex-col gap-3">
                                    <div className="flex items-baseline justify-between">
                                        <h2 id="aktif" className="text-lg font-semibold">
                                            {data.incidents.length} insiden aktif
                                        </h2>
                                        <Link href="/insiden" className="text-sm font-medium underline underline-offset-4">
                                            Lihat riwayat
                                        </Link>
                                    </div>
                                    {data.incidents.map((i) => (
                                        <IncidentItem key={i.id} incident={i} onChange={refresh} />
                                    ))}
                                </section>
                            )}
                        </div>
                    </>
                )}
            </div>
        </AppLayout>
    );
}
