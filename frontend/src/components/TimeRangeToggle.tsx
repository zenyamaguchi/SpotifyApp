import type { TimeRange } from "../services/api";

const OPTIONS: { id: TimeRange; label: string }[] = [
    { id: "short_term", label: "4 weeks" },
    { id: "medium_term", label: "6 months" },
    { id: "long_term", label: "All time" },
];

type TimeRangeToggleProps = {
    value: TimeRange;
    onChange: (value: TimeRange) => void;
};

export default function TimeRangeToggle({ value, onChange }: TimeRangeToggleProps) {
    return (
        <div className="range-toggle" role="group" aria-label="Time range">
            {OPTIONS.map((option) => (
                <button
                    key={option.id}
                    type="button"
                    aria-pressed={value === option.id}
                    onClick={() => onChange(option.id)}
                >
                    {option.label}
                </button>
            ))}
        </div>
    );
}
