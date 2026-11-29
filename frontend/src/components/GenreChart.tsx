import { useEffect, useState } from "react";
import {
    Cell,
    Pie,
    PieChart,
    ResponsiveContainer,
    Tooltip,
    type PieLabelRenderProps,
} from "recharts";

import { getGenres, type TimeRange } from "../services/api";
import LoadError from "./LoadError";

const COLORS = [
    "#1DB954",
    "#5B8CFF",
    "#F5B942",
    "#E85D4C",
    "#9B6DFF",
    "#2EC4B6",
    "#F07848",
    "#E85A9B",
    "#7BD86A",
    "#6CB6FF",
    "#84CC16",
    "#06B6D4",
    "#A78BFA",
    "#FACC15",
    "#FB7185",
    "#34D399",
    "#60A5FA",
    "#F472B6",
    "#FBBF24",
    "#818CF8",
];

type Genre = {
    genre: string;
    count: number;
};

const LABEL_SHARE = 0.12;
const CHART_FONT = '"Inter Variable", Inter, "Helvetica Neue", Arial, sans-serif';

function useChartHeight(): number {
    const [height, setHeight] = useState(250);

    useEffect(() => {
        const query = window.matchMedia("(max-width: 700px)");
        const apply = () => setHeight(query.matches ? 200 : 250);
        apply();
        query.addEventListener("change", apply);
        return () => query.removeEventListener("change", apply);
    }, []);

    return height;
}

function sliceLabel(name: string): string {
    return name.length > 16 ? `${name.slice(0, 15)}…` : name;
}

function labelFill(hex: string): string {
    const value = Number.parseInt(hex.slice(1), 16);
    const red = (value >> 16) & 255;
    const green = (value >> 8) & 255;
    const blue = value & 255;
    const luminance = (0.2126 * red + 0.7152 * green + 0.0722 * blue) / 255;
    return luminance > 0.62 ? "#0b0b0b" : "#ffffff";
}

function renderSliceLabel(props: PieLabelRenderProps, genres: Genre[]) {
    const { cx, cy, midAngle, innerRadius, outerRadius, index, percent } = props;
    const genre = genres[index];
    if (
        midAngle === undefined ||
        percent === undefined ||
        percent < LABEL_SHARE ||
        genre === undefined
    ) {
        return null;
    }

    const radius = innerRadius + (outerRadius - innerRadius) * 0.58;
    const radian = Math.PI / 180;
    const x = Math.round(cx + radius * Math.cos(-midAngle * radian));
    const y = Math.round(cy + radius * Math.sin(-midAngle * radian));

    let angle = -midAngle;
    angle = ((angle % 360) + 360) % 360;
    if (angle > 90 && angle < 270) {
        angle -= 180;
    }

    return (
        <text
            className="chart-label"
            x={x}
            y={y}
            fill={labelFill(COLORS[index % COLORS.length])}
            stroke="none"
            textAnchor="middle"
            dominantBaseline="central"
            fontFamily={CHART_FONT}
            fontSize={12}
            fontWeight={600}
            letterSpacing="-0.02em"
            transform={`rotate(${Math.round(angle)}, ${x}, ${y})`}
        >
            {sliceLabel(genre.genre)}
        </text>
    );
}

type GenreChartProps = {
    timeRange: TimeRange;
};

function GenreChart({ timeRange }: GenreChartProps) {
    const [genres, setGenres] = useState<Genre[]>([]);
    const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
    const height = useChartHeight();

    useEffect(() => {
        let cancelled = false;
        setStatus("loading");

        getGenres(timeRange)
            .then((data) => {
                if (cancelled) {
                    return;
                }
                const formatted = Object.entries(data)
                    .map(([genre, count]) => ({ genre, count }))
                    .sort((a, b) => b.count - a.count);
                setGenres(formatted);
                setStatus("ready");
            })
            .catch(() => {
                if (!cancelled) {
                    setStatus("error");
                }
            });

        return () => {
            cancelled = true;
        };
    }, [timeRange]);

    if (status === "loading") {
        return (
            <div className="chart-slot" style={{ minHeight: height }}>
                <p className="status">Loading genres…</p>
            </div>
        );
    }

    if (status === "error") {
        return <LoadError label="your genre mix" />;
    }

    if (genres.length === 0) {
        return <p className="status">No genre data for this range yet.</p>;
    }

    return (
        <div className="genre-chart">
            <div className="chart-row">
                <div className="chart-frame" style={{ height }}>
                    <ResponsiveContainer width="100%" height={height}>
                        <PieChart margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
                            <Pie
                                data={genres}
                                dataKey="count"
                                nameKey="genre"
                                cx="50%"
                                cy="50%"
                                outerRadius="76%"
                                labelLine={false}
                                label={(props) => renderSliceLabel(props, genres)}
                                stroke="#121212"
                                strokeWidth={2}
                                isAnimationActive={false}
                            >
                                {genres.map((entry, index) => (
                                    <Cell
                                        key={`cell-${entry.genre}`}
                                        fill={COLORS[index % COLORS.length]}
                                    />
                                ))}
                            </Pie>
                            <Tooltip
                                contentStyle={{
                                    background: "#181818",
                                    border: "1px solid rgba(255,255,255,0.12)",
                                    borderRadius: 10,
                                    color: "#fff",
                                    fontFamily: CHART_FONT,
                                    fontSize: 13,
                                    fontWeight: 500,
                                    letterSpacing: "-0.011em",
                                }}
                                itemStyle={{ color: "#fff", fontFamily: CHART_FONT, fontWeight: 500 }}
                                labelStyle={{ color: "#b3b3b3", fontFamily: CHART_FONT, fontWeight: 600 }}
                            />
                        </PieChart>
                    </ResponsiveContainer>
                </div>
                <ul className="genre-legend" aria-label="Genres">
                    {genres.map((entry, index) => (
                        <li key={entry.genre}>
                            <span
                                className="swatch"
                                style={{ background: COLORS[index % COLORS.length] }}
                            />
                            <span className="genre-name">{entry.genre}</span>
                            <span className="genre-count">{entry.count}</span>
                        </li>
                    ))}
                </ul>
            </div>
        </div>
    );
}

export default GenreChart;
