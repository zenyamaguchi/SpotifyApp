import { useState } from "react";
import Header from "../components/Header";
import TimeRangeToggle from "../components/TimeRangeToggle";
import TopArtistsList from "../components/TopArtistsList";
import TopTracksList from "../components/TopTracksList";
import type { TimeRange } from "../services/api";

function TopMusic() {
    const [timeRange, setTimeRange] = useState<TimeRange>("medium_term");

    return (
        <div className="page">
            <Header />
            <div className="page-intro">
                <div>
                    <h1>Top artists and songs</h1>
                    <p className="lede">Ranked from your Spotify listening.</p>
                </div>
                <TimeRangeToggle value={timeRange} onChange={setTimeRange} />
            </div>
            <div className="top-grid">
                <section className="panel" aria-labelledby="top-artists-heading">
                    <h2 id="top-artists-heading">Top artists</h2>
                    <TopArtistsList timeRange={timeRange} limit={10} variant="detailed" />
                </section>
                <section className="panel" aria-labelledby="top-songs-heading">
                    <h2 id="top-songs-heading">Top songs</h2>
                    <TopTracksList timeRange={timeRange} limit={10} />
                </section>
            </div>
        </div>
    );
}

export default TopMusic;
