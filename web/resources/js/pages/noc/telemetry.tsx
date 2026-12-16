import { num, seriesColor } from '@/components/noc/format';
import { METRICS, MetricChart } from '@/components/noc/metric-chart';
import { PageHeader, PollError } from '@/components/noc/page-header';
import { RangePicker } from '@/components/noc/range-picker';
import { usePoll } from '@/hooks/use-poll';
import AppLayout from '@/layouts/app-layout';
import { cn } from '@/lib/utils';
import type { NocNode, SeriesResponse } from '@/types/noc';
import { Head } from '@inertiajs/react';
import { useMemo, useState } from 'react';

export default function Telemetry() {
    const { data: list } = usePoll<{ nodes: NocNode[] }>('nodes', 15000);
    const [hidden, setHidden] = useState<string[]>([]);
    const [range, setRange] = useState('15m');

    const nodes = useMemo(() => (list?.nodes ?? []).filter((n) => n.is_active).slice(0, 8), [list]);
    const shown = nodes.filter((n) => !hidden.includes(n.node_id));
    const colors = useMemo(() => Object.fromEntries(nodes.map((n, i) => [n.node_id, seriesColor(i)])), [nodes]);
    const { data, error } = usePoll<SeriesResponse>(
        shown.length ? `comparison?nodes=${shown.map((n) => n.node_id).join(',')}&range=${range}` : null,
        range === '5m' || range === '15m' ? 3000 : 15000,
    );
    const toggle = (id: string) => setHidden((h) => (h.includes(id) ? h.filter((x) => x !== id) : [...h, id]));

    return (
        <AppLayout breadcrumbs={[{ title: 'Telemetri', href: '/telemetri' }]}>
            <Head title="Telemetri" />
            <div className="flex flex-col gap-5 p-4 md:p-6">
                <PageHeader
                    title="Perbandingan antar node"
                    description="Jika semua garis tegangan jatuh bersamaan, sumbernya PLN. Jika hanya satu, cek panel ruangan itu."
                />
                <div className="flex flex-wrap items-center justify-between gap-4">
                    <div className="flex flex-wrap gap-2" role="group" aria-label="Pilih node">
                        {nodes.map((n) => {
                            const on = !hidden.includes(n.node_id);
                            return (
                                <button
                                    key={n.node_id}
                                    type="button"
                                    aria-pressed={on}
                                    onClick={() => toggle(n.node_id)}
                                    className={cn(
                                        'focus-visible:ring-ring bg-card flex min-h-10 items-center gap-2 rounded-md border px-3 text-sm font-medium outline-none focus-visible:ring-2',
                                        !on && 'text-muted-foreground border-dashed bg-transparent',
                                    )}
                                >
                                    <span className="h-1 w-4 rounded-full" style={{ background: on ? colors[n.node_id] : 'var(--input)' }} />
                                    {n.name}
                                </button>
                            );
                        })}
                    </div>
                    <RangePicker value={range} onChange={setRange} />
                </div>
                <PollError message={error} />
                {shown.length === 0 ? (
                    <p className="text-muted-foreground">Pilih minimal satu node di atas.</p>
                ) : (
                    data && (
                        <>
                            <div className="grid gap-4 xl:grid-cols-2">
                                {METRICS.map((m) => (
                                    <MetricChart key={m.key} data={data} metric={m} colors={colors} />
                                ))}
                            </div>
                            <details className="bg-card rounded-md border">
                                <summary className="cursor-pointer px-4 py-3 font-semibold">Lihat sebagai tabel</summary>
                                <SummaryTable data={data} />
                            </details>
                        </>
                    )
                )}
            </div>
        </AppLayout>
    );
}

function SummaryTable({ data }: { data: SeriesResponse }) {
    return (
        <div className="overflow-x-auto border-t">
            <table className="w-full min-w-[48rem] text-left text-sm">
                <caption className="text-muted-foreground px-4 pt-3 text-left">Minimum, rata-rata, dan maksimum pada rentang yang dipilih.</caption>
                <thead>
                    <tr className="border-b">
                        <th scope="col" className="px-4 py-2 font-medium">
                            Node
                        </th>
                        {METRICS.map((m) => (
                            <th key={m.key} scope="col" className="px-4 py-2 font-medium">
                                {m.title} ({m.unit})
                            </th>
                        ))}
                    </tr>
                </thead>
                <tbody className="divide-y">
                    {data.series.map((s) => (
                        <tr key={s.node_id}>
                            <th scope="row" className="px-4 py-2 font-medium">
                                {s.name}
                            </th>
                            {METRICS.map((m) => {
                                const v = s.points.map((p) => p[m.key]).filter((x): x is number => x !== null && x !== undefined);
                                return (
                                    <td key={m.key} className="px-4 py-2 tabular-nums">
                                        {v.length
                                            ? `${num(Math.min(...v), m.digits)} / ${num(v.reduce((a, b) => a + b, 0) / v.length, m.digits)} / ${num(Math.max(...v), m.digits)}`
                                            : '–'}
                                    </td>
                                );
                            })}
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}
