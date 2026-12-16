import { FAMILIES, num } from '@/components/noc/format';
import { IncidentItem } from '@/components/noc/incident-item';
import { PageHeader, PollError } from '@/components/noc/page-header';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { usePoll } from '@/hooks/use-poll';
import AppLayout from '@/layouts/app-layout';
import type { Incident } from '@/types/noc';
import { Head } from '@inertiajs/react';
import { useState } from 'react';

const STATES = [
    ['all', 'Semua'],
    ['active', 'Aktif'],
    ['unreviewed', 'Belum dinilai'],
];

export default function Incidents() {
    const [state, setState] = useState('all');
    const [family, setFamily] = useState('semua');
    const query = `incidents?state=${state}${family !== 'semua' ? `&family=${family}` : ''}`;
    const { data, error, refresh } = usePoll<{ incidents: Incident[]; feedback: { valid: number; false_alarm: number } }>(query, 3000);
    const rated = data ? data.feedback.valid + data.feedback.false_alarm : 0;

    return (
        <AppLayout breadcrumbs={[{ title: 'Insiden', href: '/insiden' }]}>
            <Head title="Insiden" />
            <div className="flex max-w-5xl flex-col gap-5 p-4 md:p-6">
                <PageHeader
                    title="Pusat insiden"
                    description={
                        rated
                            ? `${data?.feedback.valid} dari ${rated} insiden yang dinilai teknisi memang benar (${num((100 * (data?.feedback.valid ?? 0)) / rated)}%).`
                            : 'Nilai tiap insiden: benar atau alarm palsu. Penilaian ini menjadi ukuran ketepatan AI di lapangan.'
                    }
                />
                <div className="flex flex-wrap gap-3">
                    <ToggleGroup type="single" variant="outline" value={state} onValueChange={(v) => v && setState(v)} aria-label="Saring status">
                        {STATES.map(([key, text]) => (
                            <ToggleGroupItem
                                key={key}
                                value={key}
                                className="bg-card data-[state=on]:bg-primary data-[state=on]:text-primary-foreground h-10 px-4 whitespace-nowrap"
                            >
                                {text}
                            </ToggleGroupItem>
                        ))}
                    </ToggleGroup>
                    <Select value={family} onValueChange={setFamily}>
                        <SelectTrigger className="bg-card h-10 w-44" aria-label="Saring jenis">
                            <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                            <SelectItem value="semua">Semua jenis</SelectItem>
                            {Object.entries(FAMILIES).map(([key, text]) => (
                                <SelectItem key={key} value={key}>
                                    {text}
                                </SelectItem>
                            ))}
                        </SelectContent>
                    </Select>
                </div>
                <PollError message={error} />
                {!data && !error && <Skeleton className="h-64" />}
                {data?.incidents.length === 0 && (
                    <p className="text-muted-foreground">
                        Tidak ada insiden untuk saringan ini. Jalankan satu skenario di halaman Simulator untuk mencoba.
                    </p>
                )}
                {data?.incidents.map((i) => <IncidentItem key={i.id} incident={i} onChange={refresh} />)}
            </div>
        </AppLayout>
    );
}
