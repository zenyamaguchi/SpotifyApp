import { useEffect, useState } from "react";
import DiscoveryMap from "../components/DiscoveryMap";
import Header from "../components/Header";
import TimeRangeToggle from "../components/TimeRangeToggle";
import { getDiscoveryMap, type DiscoveryMap as DiscoveryMapData, type TimeRange } from "../services/api";

function Explore() {
    const [timeRange, setTimeRange] = useState<TimeRange>("medium_term");
    const [map, setMap] = useState<DiscoveryMapData | null>(null);
    const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

    useEffect(() => {
        let cancelled = false;
        setStatus("loading");
        getDiscoveryMap(timeRange)
            .then((data) => {
                if (cancelled) {
                    return;
                }
                setMap(data);
                setStatus(data.available ? "ready" : "error");
            })
            .catch(() => {
                if (!cancelled) {
                    setMap(null);
                    setStatus("error");
                }
            });
        return () => {
            cancelled = true;
        };
    }, [timeRange]);

    const message = map?.reason === "unconfigured"
        ? "A discovery map shows up here once an LLM API key is set on the server."
        : map?.reason === "empty"
            ? "Not enough artists in this range to draw a map yet."
            : map?.detail
                ? `Couldn't map your artists. ${map.detail}`
                : "Couldn't map your artists. Try another time range in a moment.";

    return (
        <div className="page">
            <Header />
            <div className="page-intro">
                <div>
                    <h1>Explore your music universe</h1>
                    <p className="lede">
                        Artists with similar descriptions sit closer together. Click one for its nearest neighbors.
                    </p>
                </div>
                <TimeRangeToggle value={timeRange} onChange={setTimeRange} />
            </div>
            {status === "loading" && <p className="status">Mapping your artists…</p>}
            {status === "error" && <p className="status error">{message}</p>}
            {status === "ready" && map && (
                <>
                    {map.note && <p className="map-note">{map.note}</p>}
                    <DiscoveryMap artists={map.artists} clusters={map.clusters} />
                </>
            )}
        </div>
    );
}

export default Explore;
