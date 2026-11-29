import { useEffect, useState } from "react";
import { getTopArtists, type Artist, type TimeRange } from "../services/api";
import Artwork from "./Artwork";
import LoadError from "./LoadError";

type TopArtistsListProps = {
    timeRange: TimeRange;
    limit: number;
    variant: "compact" | "detailed";
};

export default function TopArtistsList({ timeRange, limit, variant }: TopArtistsListProps) {
    const [artists, setArtists] = useState<Artist[]>([]);
    const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

    useEffect(() => {
        let cancelled = false;
        setStatus("loading");

        getTopArtists(timeRange, limit)
            .then((data) => {
                if (!cancelled) {
                    setArtists(data);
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
        return <p className="status">Loading artists…</p>;
    }

    if (status === "error") {
        return <LoadError label="top artists" />;
    }

    if (artists.length === 0) {
        return <p className="status">No top artists for this range yet.</p>;
    }

    return (
        <ol className={`media-list ${variant}`}>
            {artists.map((artist, index) => (
                <li key={`${artist.name}-${index}`}>
                    <span className="rank" aria-hidden="true">
                        {index + 1}
                    </span>
                    <Artwork src={artist.image} name={artist.name} shape="circle" />
                    <div className="media-copy">
                        <p className="media-title">{artist.name}</p>
                        {variant === "detailed" && artist.genres.length > 0 && (
                            <p className="media-sub">{artist.genres.slice(0, 2).join(" · ")}</p>
                        )}
                    </div>
                </li>
            ))}
        </ol>
    );
}
