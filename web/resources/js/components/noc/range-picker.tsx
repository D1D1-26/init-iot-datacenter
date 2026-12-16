import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';

const RANGES = [
    ['5m', '5 menit'],
    ['15m', '15 menit'],
    ['1h', '1 jam'],
    ['24h', '24 jam'],
    ['7d', '7 hari'],
];

export function RangePicker({ value, onChange }: { value: string; onChange: (value: string) => void }) {
    return (
        <ToggleGroup type="single" variant="outline" value={value} onValueChange={(v) => v && onChange(v)} aria-label="Rentang waktu">
            {RANGES.map(([key, text]) => (
                <ToggleGroupItem
                    key={key}
                    value={key}
                    className="bg-card data-[state=on]:bg-primary data-[state=on]:text-primary-foreground h-10 px-3 whitespace-nowrap"
                >
                    {text}
                </ToggleGroupItem>
            ))}
        </ToggleGroup>
    );
}
