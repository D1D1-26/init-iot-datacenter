import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { api } from '@/lib/api';
import { cn } from '@/lib/utils';
import type { Incident } from '@/types/noc';
import { Link } from '@inertiajs/react';
import { BellOff, Check, CheckCheck, OctagonAlert, ThumbsDown, ThumbsUp, TriangleAlert } from 'lucide-react';
import { useState } from 'react';
import { clock, dateTime, duration, familyOf, labelText, num } from './format';
import { SimTag } from './page-header';

/** Satu insiden: apa yang terjadi, kenapa AI menyimpulkan itu, dan apa yang harus dilakukan. */
export function IncidentItem({ incident: i, onChange, showNode = true }: { incident: Incident; onChange: () => void; showNode?: boolean }) {
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [note, setNote] = useState(i.note ?? '');

    const send = async (action: string, body: unknown = {}) => {
        setBusy(true);
        setError(null);
        try {
            await api(`incidents/${i.id}/${action}`, { method: 'POST', body });
            onChange();
        } catch (e) {
            setError((e as Error).message);
        } finally {
            setBusy(false);
        }
    };
    const critical = i.severity === 'CRITICAL';
    const Icon = !i.active ? Check : critical ? OctagonAlert : TriangleAlert;

    return (
        <article className={cn('bg-card rounded-md border p-4', i.active && (critical ? 'border-crit' : 'border-warn'))}>
            <header className="flex items-start gap-3">
                <span
                    className={cn(
                        'mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-md',
                        !i.active ? 'bg-muted text-muted-foreground' : critical ? 'bg-crit text-white' : 'bg-warn-soft text-warn-ink',
                    )}
                >
                    <Icon className="size-5" aria-hidden />
                </span>
                <div className="min-w-0 flex-1">
                    <h3 className="text-lg leading-snug font-semibold">{labelText(i.type)}</h3>
                    {showNode && (
                        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                            <Link href={`/rak/${i.node.node_id}`} className="font-medium underline-offset-4 hover:underline">
                                {i.node.name}
                            </Link>
                            {i.node.is_simulated && <SimTag />}
                        </p>
                    )}
                    <p className="text-muted-foreground text-sm tabular-nums">
                        {i.active
                            ? `Sejak ${clock(i.opened_at)}, sudah ${duration(i.opened_at)}`
                            : `${dateTime(i.opened_at)}, selama ${duration(i.opened_at, i.cleared_at ?? i.last_seen_at)}`}
                        {i.is_backfill && ' (dari data MicroSD)'}
                    </p>
                </div>
                <span className="text-sm font-semibold whitespace-nowrap">{i.active ? (critical ? 'Kritis' : 'Peringatan') : 'Selesai'}</span>
            </header>

            <dl className="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[8rem_1fr]">
                <dt className="text-muted-foreground">Bukti</dt>
                <dd>
                    {i.reasons.map((r) => (
                        <p key={r}>{r}</p>
                    ))}
                </dd>
                <dt className="text-muted-foreground">Akar masalah</dt>
                <dd>{i.root_cause ?? familyOf(i.family)}</dd>
                <dt className="text-muted-foreground">Tindakan</dt>
                <dd className="font-medium">{i.recommendation}</dd>
                <dt className="text-muted-foreground">Ditemukan oleh</dt>
                <dd>
                    {i.layer}
                    {i.score !== null && `, skor ${num(i.score)}`}
                </dd>
                {i.acknowledged_by && i.acknowledged_at && (
                    <>
                        <dt className="text-muted-foreground">Ditangani</dt>
                        <dd>
                            {i.acknowledged_by}, {clock(i.acknowledged_at)}
                        </dd>
                    </>
                )}
            </dl>

            <div className="mt-4 flex flex-wrap items-center gap-2 border-t pt-3">
                {i.active && i.status === 'open' && (
                    <Button onClick={() => send('acknowledge')} disabled={busy}>
                        <BellOff /> Saya tangani
                    </Button>
                )}
                {i.active && i.status === 'acknowledged' && (
                    <Button onClick={() => send('resolve')} disabled={busy} variant="outline">
                        <CheckCheck /> Tandai selesai
                    </Button>
                )}
                <Input
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    maxLength={500}
                    placeholder="Catatan (opsional)"
                    aria-label="Catatan hasil pengecekan"
                    className="h-9 min-w-40 flex-1"
                />
                {(['valid', 'false_alarm'] as const).map((value) => (
                    <Button
                        key={value}
                        variant={i.feedback === value ? 'default' : 'outline'}
                        aria-pressed={i.feedback === value}
                        disabled={busy}
                        onClick={() => send('feedback', { feedback: value, note: note || null })}
                    >
                        {value === 'valid' ? <ThumbsUp /> : <ThumbsDown />}
                        {value === 'valid' ? 'Benar' : 'Alarm palsu'}
                    </Button>
                ))}
            </div>
            {error && (
                <p role="alert" className="text-crit-ink mt-2 text-sm font-medium">
                    {error}
                </p>
            )}
        </article>
    );
}
