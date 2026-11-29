import { useEffect, useState } from "react";
import { getTopTracks, type TimeRange, type Track } from "../services/api";
import Artwork from "./Artwork";
import LoadError from "./LoadError";

type TopTracksListProps = {
    timeRange: TimeRange;
    limit: number;
};

export default function TopTracksList({ timeRange, limit }: TopTracksListProps) {
    const [tracks, setTracks] = useState<Track[]>([]);
    const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

    useEffect(() => {
        let cancelled = false;
        setStatus("loading");

        getTopTracks(timeRange, limit)
            .then((data) => {
                if (!cancelled) {
                    setTracks(data);
                    setStatus("ready");
                }
            })
            .catch(() => {
                if (!cancelled) {
                    setStatus("error");
                }
            });

        return () => {
            cancelled = true;
        };
    }, [timeRange, limit]);

    if (status === "loading") {
        return <p className="status">Loading songs…</p>;
    }

    if (status === "error") {
        return <LoadError label="top songs" />;
    }

    if (tracks.length === 0) {
        return <p className="status">No top songs for this range yet.</p>;
    }

    return (
        <ol className="media-list detailed">
            {tracks.map((track, index) => (
                <li key={`${track.name}-${track.artists}-${index}`}>
                    <span className="rank" aria-hidden="true">
                        {index + 1}
                    </span>
                    <Artwork src={track.image} name={track.name} shape="square" />
                    <div className="media-copy">
                        <p className="media-title">{track.name}</p>
                        <p className="media-sub">
                            {track.album ? `${track.artists} · ${track.album}` : track.artists}
                        </p>
                    </div>
                </li>
            ))}
        </ol>
    );
}
