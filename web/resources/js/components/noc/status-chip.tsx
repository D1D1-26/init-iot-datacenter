import { cn } from '@/lib/utils';
import type { NodeStatus } from '@/types/noc';
import { CircleCheck, CircleDashed, OctagonAlert, TriangleAlert, Unplug } from 'lucide-react';

const STYLE: Record<NodeStatus, { text: string; icon: typeof CircleCheck; className: string }> = {
    NORMAL: { text: 'Normal', icon: CircleCheck, className: 'bg-good-soft text-good-ink' },
    WARNING: { text: 'Peringatan', icon: TriangleAlert, className: 'bg-warn-soft text-warn-ink' },
    CRITICAL: { text: 'Kritis', icon: OctagonAlert, className: 'bg-crit text-white' },
    OFFLINE: { text: 'Offline', icon: Unplug, className: 'bg-muted text-muted-foreground' },
    PENDING: { text: 'Menunggu data', icon: CircleDashed, className: 'bg-muted text-muted-foreground' },
};

export function StatusChip({ status, className }: { status: NodeStatus; className?: string }) {
    const { text, icon: Icon, className: tone } = STYLE[status] ?? STYLE.PENDING;
    return (
        <span className={cn('inline-flex shrink-0 items-center gap-1.5 rounded-sm px-2 py-1 text-sm leading-none font-semibold', tone, className)}>
            <Icon className="size-4" aria-hidden />
            {text}
        </span>
    );
}
