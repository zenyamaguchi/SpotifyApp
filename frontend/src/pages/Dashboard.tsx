import { useState } from "react";
import GenreChart from "../components/GenreChart";
import Header from "../components/Header";
import ListeningSummaryCard from "../components/ListeningSummary";
import ProfileCard from "../components/ProfileCard";
import TimeRangeToggle from "../components/TimeRangeToggle";
import TopArtistsList from "../components/TopArtistsList";
import type { TimeRange } from "../services/api";

function Dashboard() {
    const [timeRange, setTimeRange] = useState<TimeRange>("medium_term");

    return (
        <div className="page">
            <Header brandIsHeading />
            <ProfileCard />
            <section className="panel mix-panel" aria-labelledby="genre-mix-heading">
                <div className="panel-head">
                    <div>
                        <h2 id="genre-mix-heading">Genre mix</h2>
                        <p className="lede">From the artists you play most.</p>
                    </div>
                    <TimeRangeToggle value={timeRange} onChange={setTimeRange} />
                </div>
                <GenreChart timeRange={timeRange} />
                <div className="artist-block">
                    <h3>Top artists</h3>
                    <TopArtistsList timeRange={timeRange} limit={5} variant="compact" />
                </div>
                <ListeningSummaryCard timeRange={timeRange} />
                <div className="panel-footer">
                    <a className="button" href="#/top">
                        See top artists and songs
                    </a>
                    <a className="button secondary" href="#/explore">
                        Explore
                    </a>
                </div>
            </section>
        </div>
    );
}

export default Dashboard;
