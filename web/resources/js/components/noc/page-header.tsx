import { WifiOff } from 'lucide-react';
import type { ReactNode } from 'react';

export function PageHeader({ title, description, children }: { title: string; description?: string; children?: ReactNode }) {
    return (
        <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
            <div>
                <h1 className="font-display text-3xl leading-tight font-semibold">{title}</h1>
                {description && <p className="text-muted-foreground max-w-prose">{description}</p>}
            </div>
            {children}
        </header>
    );
}

export function PollError({ message }: { message: string | null }) {
    if (!message) return null;
    return (
        <p role="alert" className="bg-warn-soft text-warn-ink flex items-center gap-2 rounded-md px-4 py-2.5 font-medium">
            <WifiOff className="size-4 shrink-0" aria-hidden />
            {message} Angka di layar adalah data terakhir. Mencoba lagi otomatis.
        </p>
    );
}

export function SimTag() {
    return (
        <span className="text-muted-foreground rounded-sm border border-dashed border-current px-1.5 py-0.5 text-xs leading-none font-semibold">
            SIMULASI
        </span>
    );
}
