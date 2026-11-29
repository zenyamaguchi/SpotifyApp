import useHashRoute from "../hooks/useHashRoute";

function Mark() {
    return (
        <svg className="brand-mark" viewBox="0 0 32 32" aria-hidden="true">
            <rect width="32" height="32" rx="8" fill="#1db954" />
            <circle cx="16" cy="16" r="9" fill="#0b0b0b" />
            <path d="M16 7a9 9 0 0 1 9 9h-9V7z" fill="#1db954" />
        </svg>
    );
}

type HeaderProps = {
    brandIsHeading?: boolean;
};

export default function Header({ brandIsHeading = false }: HeaderProps) {
    const route = useHashRoute();

    return (
        <header className="site-header">
            <a className="brand" href="#/dashboard">
                <Mark />
                {brandIsHeading ? <h1>Spotify Pie</h1> : <span>Spotify Pie</span>}
            </a>
            <nav className="nav" aria-label="Primary">
                <a
                    href="#/dashboard"
                    aria-current={route === "dashboard" ? "page" : undefined}
                >
                    Mix
                </a>
                <a href="#/top" aria-current={route === "top" ? "page" : undefined}>
                    Top music
                </a>
                <a href="#/explore" aria-current={route === "explore" ? "page" : undefined}>
                    Explore
                </a>
            </nav>
        </header>
    );
}
