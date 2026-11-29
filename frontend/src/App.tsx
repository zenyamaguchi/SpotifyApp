import { useEffect, useState } from "react";
import useHashRoute from "./hooks/useHashRoute";
import Dashboard from "./pages/Dashboard";
import Explore from "./pages/Explore";
import Login from "./pages/Login";
import TopMusic from "./pages/TopMusic";
import { getProfile } from "./services/api";

type Session = "checking" | "in" | "out";

function App() {
    const [session, setSession] = useState<Session>("checking");
    const route = useHashRoute();

    useEffect(() => {
        let cancelled = false;

        getProfile()
            .then(() => {
                if (!cancelled) {
                    setSession("in");
                }
            })
            .catch(() => {
                if (!cancelled) {
                    setSession("out");
                }
            });

        return () => {
            cancelled = true;
        };
    }, []);

    if (session === "checking") {
        return (
            <div className="splash">
                <p>Loading your Spotify…</p>
            </div>
        );
    }

    if (session === "out") {
        return <Login />;
    }

    if (route === "top") {
        return <TopMusic />;
    }

    if (route === "explore") {
        return <Explore />;
    }

    return <Dashboard />;
}

export default App;
