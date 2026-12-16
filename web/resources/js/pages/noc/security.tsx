import { dateTime } from '@/components/noc/format';
import { PageHeader, PollError } from '@/components/noc/page-header';
import { usePoll } from '@/hooks/use-poll';
import AppLayout from '@/layouts/app-layout';
import { Head } from '@inertiajs/react';

interface SecurityEvent {
    id: number;
    type: string;
    ip: string | null;
    username: string | null;
    topic: string | null;
    detail: string | null;
    created_at: string;
}

const TYPES: Record<string, string> = {
    AUTH_FAILED: 'Login perangkat gagal',
    AUTH_BLOCKED: 'Tebakan kunci diblokir',
    TLS_FAILED: 'Tanpa kunci TLS',
    CLIENT_ID_HIJACK: 'Client ID dibajak',
    ACL_PUBLISH_DENIED: 'Tulis ke topik terlarang',
    ACL_SUBSCRIBE_DENIED: 'Sadap topik terlarang',
    PAYLOAD_TOO_LARGE: 'Pesan terlalu besar',
    INVALID_PAYLOAD: 'Isi data tidak valid',
    NODE_ID_MISMATCH: 'Menyamar sebagai node lain',
    REPLAY_REJECTED: 'Data lama diputar ulang',
    TIMESTAMP_REJECTED: 'Waktu data tidak wajar',
    LOGIN_FAILED: 'Login dashboard gagal',
    LOGIN_LOCKED: 'Login dashboard dikunci',
};

export default function Security() {
    const { data, error } = usePoll<{ events: SecurityEvent[]; totals: Record<string, number> }>('security-events', 3000);
    const totals = Object.entries(data?.totals ?? {});

    return (
        <AppLayout breadcrumbs={[{ title: 'Keamanan', href: '/keamanan' }]}>
            <Head title="Keamanan" />
            <div className="flex flex-col gap-6 p-4 md:p-6">
                <PageHeader title="Log keamanan" description="Percobaan yang ditolak broker MQTT, API, dan halaman login." />
                <PollError message={error} />

                <section aria-labelledby="total">
                    <h2 id="total" className="mb-2 font-semibold">
                        24 jam terakhir
                    </h2>
                    {data && totals.length === 0 && <p className="text-muted-foreground">Belum ada percobaan yang ditolak.</p>}
                    {totals.length > 0 && (
                        <ul className="grid gap-x-8 sm:grid-cols-2 xl:grid-cols-3">
                            {totals.map(([type, total]) => (
                                <li key={type} className="flex items-baseline justify-between gap-4 border-b py-2">
                                    <span>{TYPES[type] ?? type}</span>
                                    <span className="font-semibold tabular-nums">{total}</span>
                                </li>
                            ))}
                        </ul>
                    )}
                </section>

                <section aria-labelledby="log">
                    <h2 id="log" className="mb-2 font-semibold">
                        100 kejadian terakhir
                    </h2>
                    <div className="bg-card overflow-x-auto rounded-md border">
                        <table className="w-full min-w-[46rem] text-left text-sm">
                            <thead className="text-muted-foreground border-b">
                                <tr>
                                    {['Waktu', 'Kejadian', 'Asal', 'Identitas', 'Sasaran', 'Keterangan'].map((h) => (
                                        <th key={h} scope="col" className="px-4 py-2.5 font-medium">
                                            {h}
                                        </th>
                                    ))}
                                </tr>
                            </thead>
                            <tbody className="divide-y">
                                {data?.events.map((e) => (
                                    <tr key={e.id}>
                                        <td className="px-4 py-2 whitespace-nowrap tabular-nums">{dateTime(e.created_at)}</td>
                                        <td className="px-4 py-2 font-medium">{TYPES[e.type] ?? e.type}</td>
                                        <td className="px-4 py-2 tabular-nums">{e.ip || '–'}</td>
                                        <td className="px-4 py-2 break-all">{e.username || '–'}</td>
                                        <td className="px-4 py-2 break-all">{e.topic || '–'}</td>
                                        <td className="text-muted-foreground px-4 py-2">{e.detail}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                        {data?.events.length === 0 && <p className="text-muted-foreground p-4">Log masih kosong.</p>}
                    </div>
                </section>
            </div>
        </AppLayout>
    );
}
