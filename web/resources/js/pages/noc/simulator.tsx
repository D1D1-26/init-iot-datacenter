import { labelText, num } from '@/components/noc/format';
import { PageHeader, PollError } from '@/components/noc/page-header';
import { StatusChip } from '@/components/noc/status-chip';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Label } from '@/components/ui/label';
import { usePoll } from '@/hooks/use-poll';
import AppLayout from '@/layouts/app-layout';
import { api } from '@/lib/api';
import { cn } from '@/lib/utils';
import type { NocNode } from '@/types/noc';
import { Head } from '@inertiajs/react';
import { LoaderCircle, RotateCcw } from 'lucide-react';
import { useState } from 'react';

const SCENARIOS: { key: string; name: string; what: string; expect: string }[] = [
    {
        key: 'blackout',
        name: 'Listrik padam',
        what: 'Tegangan sebelum UPS hilang, sensor daya ikut mati.',
        expect: 'Kritis dalam ±3 detik. Satu node = padam lokal, mayoritas node = padam total.',
    },
    { key: 'sag', name: 'Tegangan turun', what: 'Tegangan jatuh ke 190 V.', expect: 'Peringatan tegangan turun dalam ±3 detik.' },
    { key: 'overvoltage', name: 'Tegangan berlebih', what: 'Tegangan naik ke 248 V.', expect: 'Peringatan tegangan berlebih dalam ±3 detik.' },
    {
        key: 'overheat',
        name: 'AC ruangan mati',
        what: 'Suhu inlet naik perlahan menuju 34 °C.',
        expect: 'Peringatan sebelum batas suhu terlewati, lalu kritis.',
    },
    {
        key: 'airflow',
        name: 'Kipas tersumbat',
        what: 'Daya tetap, udara keluar makin panas.',
        expect: 'Ditemukan model AI dari rasio panas per kW, 15–60 detik.',
    },
    { key: 'server_down', name: 'Server mati', what: 'Listrik normal, beban tinggal 6%.', expect: 'Kritis non-listrik dalam ±15 detik.' },
    { key: 'load_spike', name: 'Beban melonjak', what: 'Daya naik 60%.', expect: 'Peringatan beban dalam ±15 detik.' },
    { key: 'sensor_stuck', name: 'Sensor macet', what: 'Semua angka berhenti berubah.', expect: 'Peringatan sensor setelah 1 menit.' },
    {
        key: 'offline',
        name: 'Jaringan putus',
        what: 'Node menyimpan data sendiri.',
        expect: 'Offline setelah 15 detik. Saat normal lagi, data susulan masuk dan grafik terisi.',
    },
];

const SLIDERS = [
    { key: 'voltage', name: 'Tegangan', unit: 'V', min: 100, max: 280, step: 1, normal: 221, digits: 0 },
    { key: 'load', name: 'Beban server', unit: '× normal', min: 0, max: 2, step: 0.05, normal: 1, digits: 2 },
    { key: 'inlet_target', name: 'Suhu ruangan tujuan', unit: '°C', min: 15, max: 45, step: 0.5, normal: 23, digits: 1 },
    { key: 'airflow', name: 'Hambatan udara', unit: '× normal', min: 0.5, max: 3, step: 0.1, normal: 1, digits: 1 },
];
const START = Object.fromEntries(SLIDERS.map((s) => [s.key, s.normal]));
const nameOf = (key?: string) => (key === 'custom' ? 'Pengaturan manual' : (SCENARIOS.find((s) => s.key === key)?.name ?? 'Normal'));

export default function Simulator() {
    const { data, error, refresh } = usePoll<{ nodes: NocNode[] }>('nodes', 2000);
    const nodes = (data?.nodes ?? []).filter((n) => n.is_simulated);
    const [picked, setPicked] = useState<string[]>([]);
    const [values, setValues] = useState<Record<string, number>>(START);
    const [busy, setBusy] = useState<string | null>(null);
    const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
    const targets = picked.length ? picked : nodes.slice(0, 1).map((n) => n.node_id);

    const run = async (scenario: string, ids: string[], params?: Record<string, number>) => {
        setBusy(scenario);
        setMessage(null);
        try {
            await api('simulation', { method: 'POST', body: { nodes: ids, scenario, ...(params && { params }) } });
            setMessage({ ok: true, text: `${nameOf(scenario)} dikirim ke ${ids.length} node.` });
        } catch (e) {
            setMessage({ ok: false, text: (e as Error).message });
        } finally {
            setBusy(null);
            refresh();
        }
    };

    return (
        <AppLayout breadcrumbs={[{ title: 'Simulator', href: '/simulator' }]}>
            <Head title="Simulator" />
            <div className="flex flex-col gap-6 p-4 md:p-6">
                <PageHeader title="Simulator rak" description="Pilih node, lalu buat gangguan. Node asli (ESP32) tidak bisa diatur dari sini.">
                    <Button
                        variant="outline"
                        disabled={!nodes.length || !!busy}
                        onClick={() =>
                            run(
                                'normal',
                                nodes.map((n) => n.node_id),
                            )
                        }
                    >
                        <RotateCcw /> Kembalikan semua ke normal
                    </Button>
                </PageHeader>
                <PollError message={error} />

                <fieldset>
                    <legend className="mb-2 font-semibold">Node sasaran</legend>
                    <div className="grid gap-3 md:grid-cols-3">
                        {nodes.map((n) => {
                            const on = targets.includes(n.node_id);
                            return (
                                <Label
                                    key={n.node_id}
                                    className={cn(
                                        'bg-card flex cursor-pointer items-start gap-3 rounded-md border p-4 leading-snug',
                                        on && 'border-primary ring-primary ring-1',
                                    )}
                                >
                                    <Checkbox
                                        checked={on}
                                        onCheckedChange={(c) => setPicked(c ? [...targets, n.node_id] : targets.filter((x) => x !== n.node_id))}
                                        className="mt-1"
                                    />
                                    <span className="min-w-0 flex-1">
                                        <span className="block text-base font-semibold">{n.name}</span>
                                        <span className="text-muted-foreground block text-sm font-normal">
                                            Skenario: {nameOf(n.sim_config?.scenario)}
                                        </span>
                                        <span className="mt-2 flex flex-wrap items-center gap-2 text-sm font-normal">
                                            <StatusChip status={n.status} />
                                            {n.status !== 'NORMAL' && labelText(n.label)}
                                        </span>
                                    </span>
                                </Label>
                            );
                        })}
                    </div>
                </fieldset>

                <p role="status" className={cn('min-h-6 font-medium', message && !message.ok && 'text-crit-ink')}>
                    {message?.text}
                </p>

                <section aria-labelledby="skenario" className="-mt-4">
                    <h2 id="skenario" className="mb-2 font-semibold">
                        Gangguan siap pakai
                    </h2>
                    <ul className="bg-card divide-y rounded-md border">
                        {SCENARIOS.map((s) => (
                            <li key={s.key} className="grid items-center gap-x-6 gap-y-2 px-4 py-3 md:grid-cols-[11rem_1fr_1.3fr_auto]">
                                <h3 className="font-semibold">{s.name}</h3>
                                <p className="text-sm">{s.what}</p>
                                <p className="text-muted-foreground text-sm">{s.expect}</p>
                                <Button disabled={!!busy || !targets.length} onClick={() => run(s.key, targets)} aria-label={`Jalankan ${s.name}`}>
                                    {busy === s.key && <LoaderCircle className="animate-spin" />}
                                    Jalankan
                                </Button>
                            </li>
                        ))}
                    </ul>
                </section>

                <section aria-labelledby="manual" className="bg-card rounded-md border p-4">
                    <h2 id="manual" className="font-semibold">
                        Atur sendiri
                    </h2>
                    <div className="mt-3 grid gap-x-10 gap-y-5 md:grid-cols-2">
                        {SLIDERS.map((s) => (
                            <div key={s.key}>
                                <div className="flex items-baseline justify-between">
                                    <Label htmlFor={s.key}>{s.name}</Label>
                                    <output htmlFor={s.key} className="font-semibold tabular-nums">
                                        {num(values[s.key], s.digits)} {s.unit}
                                    </output>
                                </div>
                                <input
                                    id={s.key}
                                    type="range"
                                    min={s.min}
                                    max={s.max}
                                    step={s.step}
                                    value={values[s.key]}
                                    onChange={(e) => setValues({ ...values, [s.key]: Number(e.target.value) })}
                                    className="accent-primary mt-1 h-8 w-full cursor-pointer"
                                />
                            </div>
                        ))}
                    </div>
                    <div className="mt-4 flex gap-2">
                        <Button disabled={!!busy || !targets.length} onClick={() => run('custom', targets, values)}>
                            Terapkan
                        </Button>
                        <Button variant="outline" onClick={() => setValues(START)}>
                            Nilai awal
                        </Button>
                    </div>
                </section>
            </div>
        </AppLayout>
    );
}
