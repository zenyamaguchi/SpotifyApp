import { useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import {
    getSimilarArtists,
    type MapArtist,
    type MapCluster,
    type SimilarArtist,
    type SimilarArtists,
} from "../services/api";
import Artwork from "./Artwork";

type DiscoveryMapProps = {
    artists: MapArtist[];
    clusters: MapCluster[];
};

const MIN_ZOOM = 0.8;
const MAX_ZOOM = 4;

export default function DiscoveryMap({ artists, clusters }: DiscoveryMapProps) {
    const svgRef = useRef<SVGSVGElement>(null);
    const [zoom, setZoom] = useState(1);
    const [pan, setPan] = useState({ x: 0, y: 0 });
    const [query, setQuery] = useState("");
    const [selectedId, setSelectedId] = useState<string | null>(null);
    const [offMap, setOffMap] = useState<MapArtist | null>(null);
    const [similar, setSimilar] = useState<SimilarArtists | null>(null);
    const [similarStatus, setSimilarStatus] = useState<"idle" | "loading" | "ready" | "error">("idle");
    const drag = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);

    const colorFor = useMemo(() => {
        const colors = new Map(clusters.map((cluster) => [cluster.id, cluster.color]));
        return (clusterId: number) => colors.get(clusterId) ?? "#1DB954";
    }, [clusters]);

    useEffect(() => {
        setSelectedId(null);
        setOffMap(null);
    }, [artists]);

    useEffect(() => {
        if (!selectedId) {
            setSimilar(null);
            setSimilarStatus("idle");
            return;
        }
        let cancelled = false;
        setSimilar(null);
        setSimilarStatus("loading");
        getSimilarArtists(selectedId)
            .then((data) => {
                if (!cancelled) {
                    setSimilar(data);
                    setSimilarStatus("ready");
                }
            })
            .catch(() => {
                if (!cancelled) {
                    setSimilar(null);
                    setSimilarStatus("error");
                }
            });
        return () => {
            cancelled = true;
        };
    }, [selectedId]);

    const needle = query.trim().toLowerCase();
    const matches = needle
        ? artists.filter((artist) => artist.name.toLowerCase().includes(needle))
        : artists;
    const matchIds = new Set(matches.map((artist) => artist.id));
    const selected = artists.find((artist) => artist.id === selectedId)
        ?? (offMap?.id === selectedId ? offMap : null);
    const selectedOnMap = selected ? artists.some((artist) => artist.id === selected.id) : false;
    const neighborIds = new Set(
        similar?.available ? similar.artists.map((artist) => artist.id) : [],
    );

    function zoomBy(factor: number) {
        setZoom((current) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, current * factor)));
    }

    function resetView() {
        setZoom(1);
        setPan({ x: 0, y: 0 });
    }

    function onPointerDown(event: ReactPointerEvent<SVGSVGElement>) {
        if ((event.target as Element).closest(".map-dot")) {
            return;
        }
        event.currentTarget.setPointerCapture(event.pointerId);
        drag.current = { x: event.clientX, y: event.clientY, panX: pan.x, panY: pan.y };
    }

    function onPointerMove(event: ReactPointerEvent<SVGSVGElement>) {
        const active = drag.current;
        const svg = svgRef.current;
        if (!active || !svg) {
            return;
        }
        const rect = svg.getBoundingClientRect();
        const dx = ((event.clientX - active.x) / rect.width) * 1000;
        const dy = ((event.clientY - active.y) / rect.height) * 700;
        setPan({ x: active.panX + dx, y: active.panY + dy });
    }

    function onPointerUp() {
        drag.current = null;
    }

    function selectArtist(artist: MapArtist) {
        setOffMap(null);
        setSelectedId(artist.id);
    }

    function selectSimilar(artist: SimilarArtist) {
        const onMap = artists.find((item) => item.id === artist.id);
        if (onMap) {
            selectArtist(onMap);
            return;
        }
        setOffMap({
            id: artist.id,
            name: artist.name,
            genres: artist.genres,
            image: artist.image,
            popularity: artist.popularity,
            x: 0,
            y: 0,
            cluster: 0,
            source: "discovery",
            spotify_url: artist.spotify_url,
            label: false,
        });
        setSelectedId(artist.id);
    }

    return (
        <div className="explore-layout">
            <section className="panel map-panel" aria-label="Artist map">
                <div className="map-toolbar">
                    <label className="map-search">
                        <span className="sr-only">Search artists</span>
                        <input
                            type="search"
                            value={query}
                            placeholder="Search artists"
                            onChange={(event) => setQuery(event.target.value)}
                        />
                    </label>
                    <ul className="cluster-legend" aria-label="Cluster colors">
                        {clusters.map((cluster) => (
                            <li key={cluster.id}>
                                <span className="swatch" style={{ background: cluster.color }} />
                                <span>{cluster.label}</span>
                            </li>
                        ))}
                    </ul>
                </div>
                {needle && (
                    <ul className="map-results">
                        {matches.slice(0, 6).map((artist) => (
                            <li key={artist.id}>
                                <button type="button" onClick={() => selectArtist(artist)}>
                                    {artist.name}
                                </button>
                            </li>
                        ))}
                        {matches.length === 0 && <li className="status">No artists match that search.</li>}
                    </ul>
                )}
                <div className="map-frame">
                    <svg
                        ref={svgRef}
                        viewBox="0 0 1000 700"
                        role="group"
                        aria-label="Artist clusters. Drag to pan."
                        onPointerDown={onPointerDown}
                        onPointerMove={onPointerMove}
                        onPointerUp={onPointerUp}
                        onPointerCancel={onPointerUp}
                    >
                        <g transform={`translate(${500 + pan.x} ${350 + pan.y}) scale(${zoom}) translate(-500 -350)`}>
                            {clusters.map((cluster) => {
                                const members = artists.filter((artist) => artist.cluster === cluster.id);
                                if (members.length === 0) {
                                    return null;
                                }
                                const cx = members.reduce((sum, artist) => sum + artist.x, 0) / members.length * 10;
                                const cy = members.reduce((sum, artist) => sum + artist.y, 0) / members.length * 7;
                                return (
                                    <circle
                                        key={`glow-${cluster.id}`}
                                        cx={cx}
                                        cy={cy}
                                        r={78 + members.length * 4}
                                        fill={cluster.color}
                                        opacity={0.16}
                                    />
                                );
                            })}
                            {artists.map((artist) => {
                                const active = artist.id === selectedId;
                                const neighbor = neighborIds.has(artist.id);
                                const dimmed = needle !== "" && !matchIds.has(artist.id);
                                const cx = artist.x * 10;
                                const cy = artist.y * 7;
                                const showName = artist.label || active || (needle !== "" && matchIds.has(artist.id));
                                return (
                                    <g
                                        key={artist.id}
                                        className="map-dot"
                                        transform={`translate(${cx} ${cy})`}
                                        opacity={dimmed ? 0.2 : 1}
                                        role="button"
                                        tabIndex={0}
                                        aria-label={artist.name}
                                        onClick={() => selectArtist(artist)}
                                        onKeyDown={(event) => {
                                            if (event.key === "Enter" || event.key === " ") {
                                                event.preventDefault();
                                                selectArtist(artist);
                                            }
                                        }}
                                    >
                                        <circle
                                            r={active ? 16 : neighbor ? 13 : 11}
                                            fill={colorFor(artist.cluster)}
                                            stroke={active || neighbor ? "#ffffff" : "rgba(0,0,0,0.45)"}
                                            strokeWidth={active ? 3 : neighbor ? 2.5 : 1.5}
                                        />
                                        {showName && (
                                            <text
                                                y={-18}
                                                textAnchor="middle"
                                                fill="#ffffff"
                                                fontSize={15}
                                                fontWeight={600}
                                                fontFamily="Inter Variable, Inter, Helvetica Neue, Arial, sans-serif"
                                            >
                                                {artist.name}
                                            </text>
                                        )}
                                    </g>
                                );
                            })}
                        </g>
                    </svg>
                    <div className="map-controls" aria-label="Map view">
                        <button type="button" onClick={() => zoomBy(1.25)} aria-label="Zoom in">+</button>
                        <button type="button" onClick={() => zoomBy(0.8)} aria-label="Zoom out">−</button>
                        <button type="button" onClick={resetView}>Reset view</button>
                    </div>
                </div>
            </section>
            <aside className="panel artist-detail" aria-live="polite">
                {selected ? (
                    <>
                        <Artwork src={selected.image} name={selected.name} shape="circle" />
                        <h2>{selected.name}</h2>
                        {selectedOnMap && (
                            <p className={`source-pill ${selected.source}`}>
                                {selected.source === "top" ? "One of your top artists" : "Discovery"}
                            </p>
                        )}
                        <p className="detail-genres">
                            {selected.genres.length > 0 ? selected.genres.join(" · ") : "No genres listed"}
                        </p>
                        <a className="button compact" href={selected.spotify_url} target="_blank" rel="noreferrer">
                            Open in Spotify
                        </a>
                        <SimilarArtistsPanel
                            status={similarStatus}
                            similar={similar}
                            onSelect={selectSimilar}
                        />
                    </>
                ) : (
                    <>
                        <h2>Choose an artist</h2>
                        <p className="lede">Click a dot to see genres, nearest neighbors, and a link to Spotify.</p>
                    </>
                )}
            </aside>
        </div>
    );
}

function SimilarArtistsPanel({
    status,
    similar,
    onSelect,
}: {
    status: "idle" | "loading" | "ready" | "error";
    similar: SimilarArtists | null;
    onSelect: (artist: SimilarArtist) => void;
}) {
    return (
        <section className="similar-artists" aria-label="Similar artists">
            <h3>Similar artists</h3>
            {status === "loading" && <p className="muted">Finding similar artists…</p>}
            {status === "error" && <p className="muted">Couldn't load similar artists.</p>}
            {status === "ready" && similar?.available && similar.artists.length > 0 && (
                <ul>
                    {similar.artists.map((artist) => (
                        <li key={artist.id}>
                            <button type="button" onClick={() => onSelect(artist)}>
                                <Artwork src={artist.image} name={artist.name} shape="circle" />
                                <span className="similar-copy">
                                    <span className="media-title">{artist.name}</span>
                                    <span className="media-sub">
                                        {artist.genres.length > 0 ? artist.genres.slice(0, 2).join(" · ") : "No genres listed"}
                                    </span>
                                </span>
                                <span className="similar-score">{Math.round(artist.similarity * 100)}%</span>
                            </button>
                        </li>
                    ))}
                </ul>
            )}
            {status === "ready" && similar?.available && similar.artists.length === 0 && (
                <p className="muted">No other artists are in the catalog yet.</p>
            )}
            {status === "ready" && similar?.reason === "not_found" && (
                <p className="muted">This artist isn't in the similarity index yet.</p>
            )}
            {status === "ready" && similar?.reason === "unconfigured" && (
                <p className="muted">Connect Postgres to rank neighbors with SQL. The map still works without it.</p>
            )}
            {status === "ready" && similar?.reason === "unavailable" && (
                <p className="muted">The similarity index is offline. The map is unchanged.</p>
            )}
        </section>
    );
}
