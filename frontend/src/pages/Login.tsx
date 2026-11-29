import { API_URL } from "../services/api";

function Login() {
    const handleLogin = () => {
        window.location.href = `${API_URL}/login`;
    };

    return (
        <main className="login">
            <div className="login-card">
                <svg className="login-mark" viewBox="0 0 32 32" aria-hidden="true">
                    <rect width="32" height="32" rx="8" fill="#1db954" />
                    <circle cx="16" cy="16" r="9" fill="#0b0b0b" />
                    <path d="M16 7a9 9 0 0 1 9 9h-9V7z" fill="#1db954" />
                </svg>
                <h1>Spotify Pie</h1>
                <p>Connect Spotify to see your genre mix, top artists, and top songs.</p>
                <button type="button" className="button" onClick={handleLogin}>
                    Log in with Spotify
                </button>
            </div>
        </main>
    );
}

export default Login;
