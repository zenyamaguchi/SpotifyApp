const DEFAULT_API_URL = "https://spotifyapp-spx5.onrender.com";

function resolveApiUrl(): string {
    const configured = import.meta.env.VITE_API_URL;
    // An explicit empty value keeps requests on this origin (the Vite dev proxy).
    if (typeof configured === "string") {
        return configured.trim().replace(/\/$/, "");
    }
    return DEFAULT_API_URL;
}

export const API_URL = resolveApiUrl();

export type TimeRange = "short_term" | "medium_term" | "long_term";

export type Profile = {
    display_name: string;
    followers: number | null;
    image: string | null;
};

export type Artist = {
    name: string;
    genres: string[];
    popularity: number;
    image: string | null;
};

export type Track = {
    name: string;
    artists: string;
    album: string;
    image: string | null;
};

export type SummaryReason = "unconfigured" | "failed" | "empty" | "busy";

export type MapCluster = {
    id: number;
    label: string;
    color: string;
};

export type MapArtist = {
    id: string;
    name: string;
    genres: string[];
    image: string | null;
    popularity: number;
    x: number;
    y: number;
    cluster: number;
    source: "top" | "discovery";
    spotify_url: string;
    label: boolean;
};

export type DiscoveryMap = {
    available: boolean;
    reason: SummaryReason | "failed" | null;
    detail: string | null;
    projection: string | null;
    embedding_model: string | null;
    note: string | null;
    clusters: MapCluster[];
    artists: MapArtist[];
};

export type ListeningSummary = {
    available: boolean;
    title: string | null;
    summary: string | null;
    cached: boolean;
    reason: SummaryReason | null;
    detail: string | null;
};

function isRecord(value: unknown): value is Record<string, unknown> {
    return typeof value === "object" && value !== null && !Array.isArray(value);
}

async function readJson(res: Response, label: string): Promise<unknown> {
    if (!res.ok) {
        throw new Error(`Failed to fetch ${label}`);
    }
    return res.json() as Promise<unknown>;
}

export function apiFetch(path: string, options: RequestInit = {}) {
    return fetch(`${API_URL}${path}`, {
        ...options,
        credentials: "include",
    });
}

function rangeQuery(timeRange: TimeRange, limit?: number): string {
    const params = new URLSearchParams({ time_range: timeRange });
    if (limit !== undefined) {
        params.set("limit", String(limit));
    }
    return params.toString();
}

export async function getProfile(): Promise<Profile> {
    const data = await readJson(await apiFetch("/profile"), "profile");
    if (!isRecord(data)) {
        throw new Error("Unexpected profile response");
    }

    const displayName =
        typeof data.display_name === "string" && data.display_name.trim() !== ""
            ? data.display_name
            : "Spotify listener";

    const followers =
        isRecord(data.followers) && typeof data.followers.total === "number"
            ? data.followers.total
            : null;

    const images = Array.isArray(data.images) ? data.images : [];
    const image =
        images
            .map((item) => (isRecord(item) && typeof item.url === "string" ? item.url : null))
            .find((url): url is string => url !== null) ?? null;

    return { display_name: displayName, followers, image };
}

export async function getGenres(timeRange: TimeRange = "medium_term"): Promise<Record<string, number>> {
    const data = await readJson(
        await apiFetch(`/genre-breakdown?${rangeQuery(timeRange)}`),
        "genres",
    );
    if (!isRecord(data)) {
        throw new Error("Unexpected genres response");
    }

    const genres: Record<string, number> = {};
    for (const [genre, count] of Object.entries(data)) {
        const numeric = typeof count === "number" ? count : Number(count);
        if (Number.isFinite(numeric) && numeric > 0) {
            genres[genre] = numeric;
        }
    }
    return genres;
}

function normalizeArtist(value: unknown): Artist | null {
    if (!isRecord(value) || typeof value.name !== "string" || value.name.trim() === "") {
        return null;
    }
    const genres = Array.isArray(value.genres)
        ? value.genres.filter((genre): genre is string => typeof genre === "string")
        : [];
    return {
        name: value.name,
        genres,
        popularity: typeof value.popularity === "number" ? value.popularity : 0,
        image: typeof value.image === "string" ? value.image : null,
    };
}

export async function getTopArtists(
    timeRange: TimeRange = "medium_term",
    limit = 20,
): Promise<Artist[]> {
    const data = await readJson(
        await apiFetch(`/top-artists?${rangeQuery(timeRange, limit)}`),
        "top artists",
    );
    if (!Array.isArray(data)) {
        throw new Error("Unexpected top artists response");
    }
    return data
        .map(normalizeArtist)
        .filter((artist): artist is Artist => artist !== null)
        .slice(0, limit);
}

function normalizeTrack(value: unknown): Track | null {
    if (!isRecord(value)) {
        return null;
    }
    const name = typeof value.name === "string" && value.name.trim() !== "" ? value.name : "Unknown track";
    const artistNames = (Array.isArray(value.artists) ? value.artists : [])
        .map((artist) => (isRecord(artist) && typeof artist.name === "string" ? artist.name : ""))
        .filter((artist) => artist !== "");
    const album = isRecord(value.album) ? value.album : null;
    const images = album && Array.isArray(album.images) ? album.images : [];
    const image =
        images
            .map((item) => (isRecord(item) && typeof item.url === "string" ? item.url : null))
            .find((url): url is string => url !== null) ?? null;

    return {
        name,
        artists: artistNames.join(", ") || "Unknown artist",
        album: album && typeof album.name === "string" ? album.name : "",
        image,
    };
}

export async function getTopTracks(
    timeRange: TimeRange = "medium_term",
    limit = 20,
): Promise<Track[]> {
    const data = await readJson(
        await apiFetch(`/top-tracks?${rangeQuery(timeRange, limit)}`),
        "top tracks",
    );

    // The API returns Spotify's paging object ({ items: [...] }).
    // An array is accepted too, in case the payload was already simplified.
    const items = Array.isArray(data) ? data : isRecord(data) && Array.isArray(data.items) ? data.items : null;
    if (!items) {
        throw new Error("Unexpected top tracks response");
    }

    return items
        .map(normalizeTrack)
        .filter((track): track is Track => track !== null)
        .slice(0, limit);
}

export async function getListeningSummary(
    timeRange: TimeRange = "medium_term",
    refresh = false,
): Promise<ListeningSummary> {
    const params = new URLSearchParams({ time_range: timeRange });
    if (refresh) {
        params.set("refresh", "1");
    }
    const data = await readJson(
        await apiFetch(`/listening-summary?${params}`),
        "listening summary",
    );
    if (!isRecord(data)) {
        throw new Error("Unexpected listening summary response");
    }

    const title = typeof data.title === "string" && data.title.trim() !== "" ? data.title.trim() : null;
    const summary =
        typeof data.summary === "string" && data.summary.trim() !== "" ? data.summary.trim() : null;
    const available = data.available === true && title !== null && summary !== null;
    const reason =
        data.reason === "unconfigured" ||
        data.reason === "failed" ||
        data.reason === "empty" ||
        data.reason === "busy"
            ? data.reason
            : null;

    const detail =
        typeof data.detail === "string" && data.detail.trim() !== ""
            ? data.detail.trim().slice(0, 240)
            : null;

    return {
        available,
        title,
        summary,
        cached: data.cached === true,
        reason: available ? null : reason ?? "failed",
        detail,
    };
}

export async function getDiscoveryMap(timeRange: TimeRange = "medium_term"): Promise<DiscoveryMap> {
    const data = await readJson(
        await apiFetch(`/api/discovery-map?${rangeQuery(timeRange)}`),
        "discovery map",
    );
    if (!isRecord(data)) {
        throw new Error("Unexpected discovery map response");
    }

    const clusters = Array.isArray(data.clusters)
        ? data.clusters.flatMap((cluster) => {
            if (!isRecord(cluster) || typeof cluster.label !== "string") {
                return [];
            }
            return [{
                id: Number(cluster.id),
                label: cluster.label,
                color: typeof cluster.color === "string" ? cluster.color : "#1DB954",
            }];
        })
        : [];

    const artists = Array.isArray(data.artists)
        ? data.artists.flatMap((artist) => {
            if (!isRecord(artist) || typeof artist.id !== "string" || typeof artist.name !== "string") {
                return [];
            }
            return [{
                id: artist.id,
                name: artist.name,
                genres: Array.isArray(artist.genres)
                    ? artist.genres.filter((genre): genre is string => typeof genre === "string")
                    : [],
                image: typeof artist.image === "string" ? artist.image : null,
                popularity: typeof artist.popularity === "number" ? artist.popularity : 0,
                x: typeof artist.x === "number" ? artist.x : 50,
                y: typeof artist.y === "number" ? artist.y : 50,
                cluster: typeof artist.cluster === "number" ? artist.cluster : 0,
                source: artist.source === "discovery" ? "discovery" as const : "top" as const,
                spotify_url: typeof artist.spotify_url === "string"
                    ? artist.spotify_url
                    : `https://open.spotify.com/artist/${artist.id}`,
                label: artist.label === true,
            }];
        })
        : [];

    const available = data.available === true && artists.length > 0;
    const reason =
        data.reason === "unconfigured" || data.reason === "failed" || data.reason === "empty" || data.reason === "busy"
            ? data.reason
            : null;

    return {
        available,
        reason: available ? null : reason ?? "failed",
        detail: typeof data.detail === "string" && data.detail.trim() !== "" ? data.detail.trim() : null,
        projection: typeof data.projection === "string" ? data.projection : null,
        embedding_model: typeof data.embedding_model === "string" ? data.embedding_model : null,
        note: typeof data.note === "string" ? data.note : null,
        clusters,
        artists,
    };
}

export type SimilarArtist = {
    id: string;
    name: string;
    genres: string[];
    image: string | null;
    popularity: number;
    spotify_url: string;
    distance: number;
    similarity: number;
};

export type SimilarArtists = {
    available: boolean;
    reason: "unconfigured" | "unavailable" | "not_found" | null;
    detail: string | null;
    artists: SimilarArtist[];
};

export async function getSimilarArtists(artistId: string, limit = 6): Promise<SimilarArtists> {
    if (!/^[A-Za-z0-9]+$/.test(artistId)) {
        throw new Error("Invalid artist id");
    }
    const params = new URLSearchParams({ limit: String(limit) });
    const data = await readJson(
        await apiFetch(`/api/artists/${artistId}/similar?${params}`),
        "similar artists",
    );
    if (!isRecord(data)) {
        throw new Error("Unexpected similar artists response");
    }

    const artists = Array.isArray(data.artists)
        ? data.artists.flatMap((artist) => {
            if (!isRecord(artist) || typeof artist.id !== "string" || typeof artist.name !== "string") {
                return [];
            }
            const similarity = typeof artist.similarity === "number" ? artist.similarity : 0;
            return [{
                id: artist.id,
                name: artist.name,
                genres: Array.isArray(artist.genres)
                    ? artist.genres.filter((genre): genre is string => typeof genre === "string")
                    : [],
                image: typeof artist.image === "string" ? artist.image : null,
                popularity: typeof artist.popularity === "number" ? artist.popularity : 0,
                spotify_url: typeof artist.spotify_url === "string"
                    ? artist.spotify_url
                    : `https://open.spotify.com/artist/${artist.id}`,
                distance: typeof artist.distance === "number" ? artist.distance : 0,
                similarity: Math.min(1, Math.max(0, similarity)),
            }];
        })
        : [];

    const reason =
        data.reason === "unconfigured" || data.reason === "unavailable" || data.reason === "not_found"
            ? data.reason
            : null;

    return {
        available: data.available === true,
        reason: data.available === true ? null : reason ?? "unavailable",
        detail: typeof data.detail === "string" && data.detail.trim() !== "" ? data.detail.trim() : null,
        artists,
    };
}
