import type { SeriesResponse } from '@/types/noc';
import { useMemo } from 'react';
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { clock, dateTime, num } from './format';

export interface Metric {
    key: string;
    title: string;
    unit: string;
    digits: number;
    /** Rentang sumbu Y minimum, supaya gerakan kecil tidak terlihat seperti gangguan besar. */
    span: number;
}

export interface Limit {
    value: number;
    text: string;
}

type Row = { t: number } & Record<string, number | null>;

/** Menggabungkan deret beberapa node. Celah data > 3 titik dibiarkan terputus, bukan disambung. */
function toRows(data: SeriesResponse, metric: string): Row[] {
    const step = data.bucket_s * 1000;
    const rows = new Map<number, Row>();
    const put = (t: number, id: string, value: number | null) => {
        const row = rows.get(t) ?? ({ t } as Row);
        row[id] = value;
        rows.set(t, row);
    };
    for (const s of data.series) {
        let prev: { t: number; v: number } | null = null;
        for (const p of s.points) {
            const v = p[metric];
            if (v === null || v === undefined) {
                prev = null;
                continue;
            }
            if (prev && p.t - prev.t <= step * 3) {
                for (let t = prev.t + step; t < p.t; t += step) put(t, s.node_id, prev.v);
            }
            put(p.t, s.node_id, v);
            prev = { t: p.t, v };
        }
    }
    const list = [...rows.values()].sort((a, b) => a.t - b.t);
    // Baris kosong di tengah celah membuat garis benar-benar terputus
    return list.flatMap((row, i) => (i > 0 && row.t - list[i - 1].t > step * 3 ? [{ t: list[i - 1].t + step } as Row, row] : [row]));
}

/** Garis bantu di angka bulat (1, 2, 5 × 10ⁿ) dengan rentang minimal `span`. */
function niceTicks(rows: Row[], ids: string[], span: number): number[] {
    let min = Infinity;
    let max = -Infinity;
    for (const row of rows) {
        for (const id of ids) {
            const v = row[id];
            if (v === null || v === undefined) continue;
            min = Math.min(min, v);
            max = Math.max(max, v);
        }
    }
    const pad = Math.max(0, (span - (max - min)) / 2);
    min = Math.max(0, min - pad);
    max += pad;
    const rough = (max - min) / 4;
    const unit = 10 ** Math.floor(Math.log10(rough));
    const step = unit * ([1, 2, 5, 10].find((m) => m * unit >= rough) ?? 10);
    const first = Math.floor(min / step);
    return Array.from({ length: Math.ceil(max / step) - first + 1 }, (_, i) => (first + i) * step);
}

export function MetricChart({
    data,
    metric,
    colors,
    limits = [],
    height = 210,
}: {
    data: SeriesResponse;
    metric: Metric;
    colors: Record<string, string>;
    limits?: Limit[];
    height?: number;
}) {
    const rows = useMemo(() => toRows(data, metric.key), [data, metric.key]);
    const long = data.to - data.from > 86_400_000;
    const last = (id: string) => rows.findLast((r) => r[id] !== null && r[id] !== undefined)?.[id] ?? null;
    const single = data.series.length === 1;
    const ticks = useMemo(
        () =>
            niceTicks(
                rows,
                data.series.map((s) => s.node_id),
                metric.span,
            ),
        [rows, data.series, metric.span],
    );

    return (
        <figure className="bg-card min-w-0 rounded-md border p-4">
            <figcaption className="mb-2 flex flex-wrap items-baseline justify-between gap-x-4">
                <span className="font-semibold">
                    {metric.title} <span className="text-muted-foreground font-normal">({metric.unit})</span>
                </span>
                {single && (
                    <span className="font-display text-xl font-semibold tabular-nums">
                        {num(last(data.series[0].node_id), metric.digits)} {metric.unit}
                    </span>
                )}
            </figcaption>
            {rows.length === 0 ? (
                <p className="text-muted-foreground flex items-center justify-center text-sm" style={{ height }}>
                    Belum ada data di rentang ini.
                </p>
            ) : (
                <ResponsiveContainer width="100%" height={height}>
                    <LineChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                        <CartesianGrid vertical={false} stroke="var(--border)" />
                        <XAxis
                            dataKey="t"
                            type="number"
                            domain={[data.from, data.to]}
                            tickFormatter={(t) =>
                                long ? new Date(t).toLocaleDateString('id-ID', { day: 'numeric', month: 'short' }) : clock(t, false)
                            }
                            tick={{ fill: 'var(--muted-foreground)', fontSize: 12 }}
                            tickLine={false}
                            axisLine={{ stroke: 'var(--input)' }}
                            minTickGap={48}
                        />
                        <YAxis
                            width={44}
                            tick={{ fill: 'var(--muted-foreground)', fontSize: 12 }}
                            tickLine={false}
                            axisLine={false}
                            ticks={ticks}
                            interval={0}
                            tickFormatter={(v) => num(v, ticks[1] - ticks[0] < 1 ? 1 : 0)}
                            domain={[ticks[0], ticks[ticks.length - 1]]}
                        />
                        <Tooltip
                            isAnimationActive={false}
                            cursor={{ stroke: 'var(--muted-foreground)', strokeWidth: 1 }}
                            content={({ active, payload, label }) =>
                                active && payload?.length ? (
                                    <div className="bg-popover rounded-md border px-3 py-2 text-sm shadow-md">
                                        <p className="text-muted-foreground tabular-nums">{dateTime(Number(label))}</p>
                                        {payload.map((p) => (
                                            <p key={String(p.dataKey)} className="flex items-center gap-2 tabular-nums">
                                                <span className="h-0.5 w-3" style={{ background: p.color }} />
                                                <span className="font-semibold">
                                                    {num(p.value as number | null, metric.digits)} {metric.unit}
                                                </span>
                                                {!single && <span className="text-muted-foreground">{p.name}</span>}
                                            </p>
                                        ))}
                                    </div>
                                ) : null
                            }
                        />
                        {limits.map((l) => (
                            <ReferenceLine
                                key={l.text}
                                y={l.value}
                                stroke="var(--crit)"
                                strokeDasharray="5 4"
                                label={{ value: l.text, position: 'insideTopRight', fill: 'var(--crit-ink)', fontSize: 12 }}
                            />
                        ))}
                        {data.series.map((s) => (
                            <Line
                                key={s.node_id}
                                dataKey={s.node_id}
                                name={s.name}
                                stroke={colors[s.node_id]}
                                strokeWidth={2}
                                dot={false}
                                activeDot={{ r: 4, stroke: 'var(--card)', strokeWidth: 2 }}
                                isAnimationActive={false}
                                type="linear"
                            />
                        ))}
                    </LineChart>
                </ResponsiveContainer>
            )}
        </figure>
    );
}

export const METRICS: Metric[] = [
    { key: 'ac_voltage_rms', title: 'Tegangan sebelum UPS', unit: 'V', digits: 1, span: 20 },
    { key: 'active_power_w', title: 'Daya', unit: 'W', digits: 0, span: 100 },
    { key: 'temp_inlet_c', title: 'Suhu udara masuk', unit: '°C', digits: 1, span: 6 },
    { key: 'temp_outlet_c', title: 'Suhu udara keluar', unit: '°C', digits: 1, span: 8 },
    { key: 'humidity_inlet_rh', title: 'Kelembapan udara masuk', unit: '%', digits: 0, span: 20 },
    { key: 'ac_current_rms', title: 'Arus', unit: 'A', digits: 2, span: 2 },
    { key: 'anomaly_score', title: 'Skor anomali AI', unit: 'dari 100', digits: 0, span: 100 },
];
