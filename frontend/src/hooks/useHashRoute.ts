import { useEffect, useState } from "react";

export type AppRoute = "dashboard" | "top";

function routeFromHash(hash: string): AppRoute {
    const path = hash.replace(/^#\/?/, "");
    if (path === "top" || path.startsWith("top/") || path.startsWith("top?")) {
        return "top";
    }
    return "dashboard";
}

export default function useHashRoute(): AppRoute {
    const [route, setRoute] = useState<AppRoute>(() => routeFromHash(window.location.hash));

    useEffect(() => {
        const sync = () => setRoute(routeFromHash(window.location.hash));
        window.addEventListener("hashchange", sync);
        return () => window.removeEventListener("hashchange", sync);
    }, []);

    return route;
}
