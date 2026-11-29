import { useEffect, useState } from "react";

export type AppRoute = "dashboard" | "top" | "explore";

function routeFromHash(hash: string): AppRoute {
    const path = hash.replace(/^#\/?/, "");
    if (path === "top" || path.startsWith("top/") || path.startsWith("top?")) {
        return "top";
    }
    if (path === "explore" || path.startsWith("explore/") || path.startsWith("explore?")) {
        return "explore";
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
