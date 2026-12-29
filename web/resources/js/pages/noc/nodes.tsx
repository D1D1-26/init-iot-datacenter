import InputError from '@/components/input-error';
import { dateTime } from '@/components/noc/format';
import { PageHeader, PollError, SimTag } from '@/components/noc/page-header';
import { StatusChip } from '@/components/noc/status-chip';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { usePoll } from '@/hooks/use-poll';
import AppLayout from '@/layouts/app-layout';
import { api, ApiError } from '@/lib/api';
import type { NocNode } from '@/types/noc';
import { Head, Link } from '@inertiajs/react';
import { BrainCircuit, Check, Clock, KeyRound, Pencil, Plus, Power, QrCode, Trash2 } from 'lucide-react';
import { FormEvent, useState } from 'react';

interface Broker {
    host: string;
    port: number;
}
/** kode profil => nama dan laju naik suhu (°C/menit) yang dianggap tidak wajar */
type Profiles = Record<string, { name: string; roc_warn: number }>;

const TEXT_FIELDS = [
    ['name', 'Nama rak', 'Server Core C'],
    ['building_id', 'Gedung', 'BLDG-MAIN-01'],
    ['department_room', 'Ruangan', 'DATA_CENTER'],
    ['server_tier_role', 'Peran server', 'CORE_SERVER'],
] as const;
const LIMIT_FIELDS = [
    ['temp_limit_c', 'Batas suhu inlet (°C)', 27, 10, 60],
    ['sample_interval_s', 'Interval baca dan kirim (detik)', 3, 2, 30],
    ['humidity_min', 'Kelembapan minimum (%)', 20, 0, 60],
    ['humidity_max', 'Kelembapan maksimum (%)', 80, 61, 100],
    ['volt_min', 'Tegangan minimum (V)', 205, 80, 220],
    ['volt_max', 'Tegangan maksimum (V)', 240, 221, 300],
    ['power_limit_w', 'Batas daya rak (W, boleh kosong)', '', 1, 25000],
] as const;

/** Apakah perangkat sudah memakai pengaturan yang tersimpan? Dijawab oleh perangkatnya sendiri di tiap telemetri. */
function SyncNote({ node: n }: { node: NocNode }) {
    const [Icon, text, tone] =
        n.config_synced === true
            ? [Check, 'Perangkat sudah memakai pengaturan ini.', 'text-good-ink']
            : n.config_synced === false
              ? [Clock, 'Menunggu perangkat mengambil pengaturan baru.', 'text-warn-ink']
              : [Clock, n.last_seen_at ? 'Perangkat belum melaporkan pengaturannya.' : 'Perangkat belum pernah tersambung.', 'text-muted-foreground'];
    return (
        <p className={`flex items-center gap-1.5 text-sm font-medium ${tone}`}>
            <Icon className="size-4 shrink-0" aria-hidden /> {text}
        </p>
    );
}

export default function Nodes({ broker, profiles }: { broker: Broker; profiles: Profiles }) {
    const { data, error, refresh } = usePoll<{ nodes: NocNode[] }>('nodes', 3000);
    const [editing, setEditing] = useState<NocNode | 'new' | null>(null);
    const [qr, setQr] = useState<NocNode | null>(null);
    const [secret, setSecret] = useState<{ node_id: string; key: string } | null>(null);
    const [asking, setAsking] = useState<{ title: string; text: string; go: () => Promise<void> } | null>(null);
    const [message, setMessage] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);

    const act = async (work: () => Promise<void>) => {
        setBusy(true);
        setMessage(null);
        try {
            await work();
        } catch (e) {
            setMessage((e as Error).message);
        } finally {
            setBusy(false);
            setAsking(null);
            refresh();
        }
    };
    const train = (n: NocNode) =>
        act(async () => {
            const r = await api<{ rows: number }>(`nodes/${n.node_id}/train`, { method: 'POST', body: {} });
            setMessage(`Model ${n.name} dilatih ulang dari ${r.rows.toLocaleString('id-ID')} data normal.`);
        });

    return (
        <AppLayout breadcrumbs={[{ title: 'Node', href: '/node' }]}>
            <Head title="Node" />
            <div className="flex flex-col gap-5 p-4 md:p-6">
                <PageHeader title="Node terdaftar" description="Setiap node punya API key sendiri. Server hanya menyimpan hash-nya.">
                    <Button onClick={() => setEditing('new')}>
                        <Plus /> Tambah node
                    </Button>
                </PageHeader>
                <PollError message={error} />
                {message && (
                    <p role="status" className="bg-card rounded-md border px-4 py-2.5 font-medium">
                        {message}
                    </p>
                )}

                <ul className="bg-card divide-y rounded-md border">
                    {data?.nodes.map((n) => (
                        <li key={n.node_id} className="grid gap-x-6 gap-y-3 p-4 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-center">
                            <div>
                                <p className="flex flex-wrap items-center gap-2">
                                    <Link href={`/rak/${n.node_id}`} className="text-lg font-semibold hover:underline">
                                        {n.name}
                                    </Link>
                                    {n.is_simulated && <SimTag />}
                                    {n.is_active ? <StatusChip status={n.status} /> : <span className="text-muted-foreground text-sm">Nonaktif</span>}
                                </p>
                                <p className="text-muted-foreground text-sm">
                                    {n.node_id}, {n.building_id} / {n.department_room}, {n.server_tier_role},{' '}
                                    {profiles[n.cooling_profile]?.name ?? n.cooling_profile}
                                </p>
                                <p className="text-sm">
                                    Batas: {n.temp_limit_c} °C, {n.humidity_min}–{n.humidity_max} %RH, {n.volt_min}–{n.volt_max} V
                                    {n.power_limit_w ? `, ${n.power_limit_w} W` : ''}. Kirim tiap {n.sample_interval_s} detik. Model AI:{' '}
                                    {n.model_trained_at ? `dilatih ${dateTime(n.model_trained_at)}` : 'belum dilatih'}.
                                </p>
                                {n.is_active && <SyncNote node={n} />}
                            </div>
                            <div className="flex flex-wrap gap-2">
                                <Button variant="outline" size="sm" onClick={() => setQr(n)}>
                                    <QrCode /> QR
                                </Button>
                                <Button variant="outline" size="sm" onClick={() => setEditing(n)}>
                                    <Pencil /> Ubah
                                </Button>
                                <Button variant="outline" size="sm" disabled={busy} onClick={() => train(n)}>
                                    <BrainCircuit /> Latih AI
                                </Button>
                                {!n.is_simulated && (
                                    <Button
                                        variant="outline"
                                        size="sm"
                                        onClick={() =>
                                            setAsking({
                                                title: `Ganti API key ${n.node_id}?`,
                                                text: 'Kunci lama langsung tidak berlaku. Node terputus sampai kunci baru dimasukkan lewat Serial Monitor.',
                                                go: () =>
                                                    act(async () => {
                                                        const r = await api<{ api_key: string }>(`nodes/${n.node_id}/key`, {
                                                            method: 'POST',
                                                            body: {},
                                                        });
                                                        setSecret({ node_id: n.node_id, key: r.api_key });
                                                    }),
                                            })
                                        }
                                    >
                                        <KeyRound /> Ganti kunci
                                    </Button>
                                )}
                                <Button
                                    variant="outline"
                                    size="sm"
                                    onClick={() =>
                                        n.is_active
                                            ? setAsking({
                                                  title: `Nonaktifkan ${n.name}?`,
                                                  text: 'Perangkat berhenti mengirim data dan hilang dari ringkasan. Insiden aktifnya ditutup. Riwayatnya tetap tersimpan.',
                                                  go: () =>
                                                      act(
                                                          async () =>
                                                              void (await api(`nodes/${n.node_id}`, { method: 'PATCH', body: { is_active: false } })),
                                                      ),
                                              })
                                            : act(async () => void (await api(`nodes/${n.node_id}`, { method: 'PATCH', body: { is_active: true } })))
                                    }
                                >
                                    <Power /> {n.is_active ? 'Nonaktifkan' : 'Aktifkan'}
                                </Button>
                                {n.deletable && (
                                    <Button
                                        variant="outline"
                                        size="sm"
                                        onClick={() =>
                                            setAsking({
                                                title: `Hapus ${n.node_id}?`,
                                                text: 'Node ini belum pernah mengirim data. Kuncinya langsung tidak berlaku.',
                                                go: () => act(async () => void (await api(`nodes/${n.node_id}`, { method: 'DELETE' }))),
                                            })
                                        }
                                    >
                                        <Trash2 /> Hapus
                                    </Button>
                                )}
                            </div>
                        </li>
                    ))}
                </ul>
            </div>

            {editing && (
                <NodeForm
                    node={editing === 'new' ? null : editing}
                    profiles={profiles}
                    onClose={() => setEditing(null)}
                    onSaved={(created) => {
                        setEditing(null);
                        if (created) setSecret(created);
                        refresh();
                    }}
                />
            )}

            <Dialog open={!!qr} onOpenChange={(o) => !o && setQr(null)}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>{qr?.name}</DialogTitle>
                        <DialogDescription>
                            Tempel di rak. Pindai dengan kamera HP{window.location.protocol === 'https:' ? '' : ' di Wi-Fi yang sama'} untuk membuka
                            kondisi rak ini.
                        </DialogDescription>
                    </DialogHeader>
                    {qr && <img src={`/rak/${qr.node_id}/qr.svg`} alt={`Kode QR rak ${qr.node_id}`} className="mx-auto w-64 rounded-md bg-white" />}
                </DialogContent>
            </Dialog>

            <Dialog open={!!asking} onOpenChange={(o) => !o && setAsking(null)}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>{asking?.title}</DialogTitle>
                        <DialogDescription>{asking?.text}</DialogDescription>
                    </DialogHeader>
                    <DialogFooter>
                        <Button variant="outline" onClick={() => setAsking(null)}>
                            Batal
                        </Button>
                        <Button variant="destructive" disabled={busy} onClick={() => asking?.go()}>
                            Lanjutkan
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>

            <Dialog open={!!secret} onOpenChange={(o) => !o && setSecret(null)}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Kunci {secret?.node_id}</DialogTitle>
                        <DialogDescription>Hanya tampil sekali. Ketik perintah ini di Serial Monitor ESP32 (115200).</DialogDescription>
                    </DialogHeader>
                    {secret && (
                        <pre className="bg-muted overflow-x-auto rounded-md p-3 text-sm select-all">
                            {`node ${secret.node_id}\nkey ${secret.key}\nbroker ${broker.host} ${broker.port}\nreboot`}
                        </pre>
                    )}
                </DialogContent>
            </Dialog>
        </AppLayout>
    );
}

function NodeForm({
    node,
    profiles,
    onClose,
    onSaved,
}: {
    node: NocNode | null;
    profiles: Profiles;
    onClose: () => void;
    onSaved: (created: { node_id: string; key: string } | null) => void;
}) {
    const [errors, setErrors] = useState<Record<string, string[]>>({});
    const [general, setGeneral] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);

    const submit = async (e: FormEvent<HTMLFormElement>) => {
        e.preventDefault();
        const form = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
        const body = { ...form, power_limit_w: form.power_limit_w || null };
        setBusy(true);
        setErrors({});
        setGeneral(null);
        try {
            if (node) {
                await api(`nodes/${node.node_id}`, { method: 'PATCH', body });
                onSaved(null);
            } else {
                const r = await api<{ node: NocNode; api_key: string }>('nodes', { method: 'POST', body });
                onSaved({ node_id: r.node.node_id, key: r.api_key });
            }
        } catch (err) {
            if (err instanceof ApiError && Object.keys(err.errors).length) setErrors(err.errors);
            else setGeneral((err as Error).message);
            setBusy(false);
        }
    };
    const field = (key: string, label: string, props: React.ComponentProps<'input'>) => (
        <div key={key} className="grid content-start gap-1.5">
            <Label htmlFor={key}>{label}</Label>
            <Input id={key} name={key} aria-invalid={!!errors[key]} {...props} />
            <InputError message={errors[key]?.[0]} />
        </div>
    );

    return (
        <Dialog open onOpenChange={(o) => !o && onClose()}>
            <DialogContent className="max-h-[90svh] overflow-y-auto sm:max-w-2xl">
                <form onSubmit={submit} className="grid gap-5">
                    <DialogHeader>
                        <DialogTitle>{node ? `Ubah ${node.name}` : 'Tambah node'}</DialogTitle>
                        <DialogDescription>
                            Batas dan interval dipakai AI, server, dan alarm di perangkat. Setelah disimpan, perangkat yang tersambung langsung
                            menerimanya.
                        </DialogDescription>
                    </DialogHeader>
                    <div className="grid gap-4 sm:grid-cols-2">
                        {!node &&
                            field('node_id', 'Node ID', {
                                required: true,
                                placeholder: 'INIT-NODE-05',
                                pattern: '[A-Z0-9\\-]+',
                                title: 'Huruf besar, angka, dan tanda strip',
                            })}
                        {TEXT_FIELDS.map(([key, label, placeholder]) =>
                            field(key, label, { required: true, placeholder, defaultValue: node?.[key] }),
                        )}
                        <div className="grid content-start gap-1.5">
                            <Label htmlFor="cooling_profile">Pendingin ruangan</Label>
                            <Select
                                name="cooling_profile"
                                required
                                defaultValue={node && profiles[node.cooling_profile] ? node.cooling_profile : undefined}
                            >
                                <SelectTrigger id="cooling_profile" aria-invalid={!!errors.cooling_profile}>
                                    <SelectValue placeholder="Pilih pendingin" />
                                </SelectTrigger>
                                <SelectContent>
                                    {Object.entries(profiles).map(([key, p]) => (
                                        <SelectItem key={key} value={key}>
                                            {p.name}
                                        </SelectItem>
                                    ))}
                                </SelectContent>
                            </Select>
                            <p className="text-muted-foreground text-xs">Menentukan seberapa cepat suhu boleh naik sebelum diperingatkan.</p>
                            <InputError message={errors.cooling_profile?.[0]} />
                        </div>
                        {LIMIT_FIELDS.map(([key, label, initial, min, max]) =>
                            field(key, label, {
                                type: 'number',
                                step: key === 'sample_interval_s' ? 1 : 'any',
                                min,
                                max,
                                required: key !== 'power_limit_w',
                                defaultValue: node ? (node[key] ?? '') : initial,
                            }),
                        )}
                    </div>
                    {general && (
                        <p role="alert" className="text-crit-ink font-medium">
                            {general}
                        </p>
                    )}
                    <DialogFooter>
                        <Button type="button" variant="outline" onClick={onClose}>
                            Batal
                        </Button>
                        <Button type="submit" disabled={busy}>
                            Simpan
                        </Button>
                    </DialogFooter>
                </form>
            </DialogContent>
        </Dialog>
    );
}
