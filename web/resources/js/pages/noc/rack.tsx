import { clock, edgeText, labelText, num } from '@/components/noc/format';
import { IncidentItem } from '@/components/noc/incident-item';
import { METRICS, MetricChart, type Limit } from '@/components/noc/metric-chart';
import { PageHeader, PollError, SimTag } from '@/components/noc/page-header';
import { PowerPath } from '@/components/noc/power-path';
import { RangePicker } from '@/components/noc/range-picker';
import { StatusChip } from '@/components/noc/status-chip';
import { Skeleton } from '@/components/ui/skeleton';
import { usePoll } from '@/hooks/use-poll';
import AppLayout from '@/layouts/app-layout';
import type { Incident, NocNode, SeriesResponse } from '@/types/noc';
import { Head } from '@inertiajs/react';
import { useState } from 'react';

/** Halaman satu rak. Dibuka dari dashboard atau dari QR yang ditempel di rak (tampilan HP teknisi). */
export default function Rack({ nodeId }: { nodeId: string }) {
    const [range, setRange] = useState('15m');
    const { data, error, refresh } = usePoll<{ node: NocNode; incidents: Incident[] }>(`nodes/${nodeId}`, 2000);
    const { data: series } = usePoll<SeriesResponse>(`nodes/${nodeId}/telemetry?range=${range}`, range === '5m' || range === '15m' ? 3000 : 15000);
    const n = data?.node;
    const r = n?.latest;
    const active = data?.incidents.filter((i) => i.active) ?? [];
    const past = data?.incidents.filter((i) => !i.active) ?? [];
    const limits: Record<string, Limit[]> = n
        ? {
              temp_inlet_c: [{ value: n.temp_limit_c, text: `Batas ${num(n.temp_limit_c, n.temp_limit_c % 1 ? 1 : 0)} °C` }],
              ac_voltage_rms: [
                  { value: n.volt_min, text: `Minimum ${num(n.volt_min)} V` },
                  { value: n.volt_max, text: `Maksimum ${num(n.volt_max)} V` },
              ],
              humidity_inlet_rh: [
                  { value: n.humidity_min, text: `Minimum ${num(n.humidity_min)} %` },
                  { value: n.humidity_max, text: `Maksimum ${num(n.humidity_max)} %` },
              ],
              active_power_w: n.power_limit_w ? [{ value: n.power_limit_w, text: `Batas rak ${num(n.power_limit_w)} W` }] : [],
          }
        : {};

    return (
        <AppLayout
            breadcrumbs={[
                { title: 'Ringkasan', href: '/dashboard' },
                { title: n?.name ?? nodeId, href: `/rak/${nodeId}` },
            ]}
        >
            <Head title={n?.name ?? nodeId} />
            <div className="flex flex-col gap-5 p-4 md:p-6">
                <PollError message={error} />
                {!n ? (
                    <Skeleton className="h-80" />
                ) : (
                    <>
                        <PageHeader title={n.name}>
                            <StatusChip status={n.status} className="text-base" />
                        </PageHeader>
                        <p className="text-muted-foreground -mt-4 flex flex-wrap items-center gap-2 text-sm">
                            {n.node_id}, {n.building_id} / {n.department_room} {n.is_simulated && <SimTag />}
                        </p>

                        <section className="bg-card rounded-md border p-4 md:p-6" aria-label="Kondisi sekarang">
                            <div className="mx-auto max-w-2xl">
                                <PowerPath node={n} large />
                            </div>
                            <p className="mt-5 text-center text-lg font-semibold">{labelText(n.status === 'PENDING' ? null : n.label)}</p>
                            <p className="text-muted-foreground text-center text-sm">
                                {n.last_seen_at ? `Data terakhir pukul ${clock(n.last_seen_at)}` : 'Belum ada data dari node ini'}
                                {r?.health?.pending_queue_files ? `, ${r.health.pending_queue_files} file menunggu di MicroSD` : ''}
                                {r?.health?.wifi_rssi_dbm ? `, sinyal Wi-Fi ${r.health.wifi_rssi_dbm} dBm` : ''}.
                            </p>
                            {typeof r?.edge_anomaly_flag === 'boolean' && (
                                <p className="text-muted-foreground text-center text-sm">
                                    Alarm di perangkat: <span className="text-foreground font-medium">{edgeText(r.edge_alarm)}</span>
                                    {n.config_synced === false && '. Perangkat masih memakai batas lama'}.
                                </p>
                            )}
                            {r && (
                                <dl className="mt-5 grid grid-cols-2 gap-x-4 gap-y-3 border-t pt-4 text-center sm:grid-cols-4">
                                    {[
                                        ['Arus', `${num(r.ac_current_rms, 2)} A`],
                                        ['Faktor daya', num(r.power_factor, 2)],
                                        ['Frekuensi', `${num(r.ac_frequency_hz, 1)} Hz`],
                                        ['Energi', `${num(r.energy_total_kwh, 2)} kWh`],
                                        ['Suhu keluar', `${num(r.temp_outlet_c, 1)} °C`],
                                        ['Kelembapan', `${num(r.humidity_inlet_rh)} %`],
                                        ['Titik embun', `${num(r.dew_point_c, 1)} °C`],
                                        ['Skor AI', r.model_ready ? num(r.anomaly_score) : 'Belum dilatih'],
                                    ].map(([k, v]) => (
                                        <div key={k}>
                                            <dt className="text-muted-foreground text-sm">{k}</dt>
                                            <dd className="font-display text-xl font-semibold tabular-nums">{v}</dd>
                                        </div>
                                    ))}
                                </dl>
                            )}
                        </section>

                        {active.map((i) => (
                            <IncidentItem key={i.id} incident={i} onChange={refresh} showNode={false} />
                        ))}

                        <section aria-labelledby="grafik">
                            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                                <h2 id="grafik" className="text-lg font-semibold">
                                    Riwayat nilai
                                </h2>
                                <div className="max-w-full overflow-x-auto">
                                    <RangePicker value={range} onChange={setRange} />
                                </div>
                            </div>
                            {series && (
                                <div className="grid gap-4 xl:grid-cols-2">
                                    {METRICS.map((m) => (
                                        <MetricChart
                                            key={m.key}
                                            data={series}
                                            metric={m}
                                            colors={{ [nodeId]: 'var(--series-1)' }}
                                            limits={limits[m.key]}
                                            height={180}
                                        />
                                    ))}
                                </div>
                            )}
                        </section>

                        {past.length > 0 && (
                            <section aria-labelledby="riwayat" className="flex flex-col gap-3">
                                <h2 id="riwayat" className="text-lg font-semibold">
                                    Insiden sebelumnya
                                </h2>
                                {past.map((i) => (
                                    <IncidentItem key={i.id} incident={i} onChange={refresh} showNode={false} />
                                ))}
                            </section>
                        )}
                    </>
                )}
            </div>
        </AppLayout>
    );
}
