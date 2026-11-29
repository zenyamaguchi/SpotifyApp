import { API_URL } from "../services/api";

export default function LoadError({ label }: { label: string }) {
    return (
        <p className="status error">
            Couldn't load {label}.{" "}
            <a href={`${API_URL}/login`}>Log in again</a> so Spotify can share your top music.
        </p>
    );
}
