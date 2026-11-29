import { useEffect, useState } from "react";
import { getProfile, type Profile } from "../services/api";

function ProfileCard() {
    const [profile, setProfile] = useState<Profile | null>(null);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
        let cancelled = false;

        getProfile()
            .then((data) => {
                if (!cancelled) {
                    setProfile(data);
                }
            })
            .catch(() => {
                if (!cancelled) {
                    setFailed(true);
                }
            });

        return () => {
            cancelled = true;
        };
    }, []);

    if (failed) {
        return (
            <div className="profile-card">
                <p className="status error">Couldn't load your profile.</p>
            </div>
        );
    }

    if (!profile) {
        return (
            <div className="profile-card">
                <p className="status">Loading profile…</p>
            </div>
        );
    }

    const initial = profile.display_name.slice(0, 1).toUpperCase();

    return (
        <div className="profile-card">
            {profile.image ? (
                <img
                    src={profile.image}
                    alt={`${profile.display_name}'s profile`}
                    className="profile-picture"
                />
            ) : (
                <span className="profile-picture fallback" aria-hidden="true">
                    {initial}
                </span>
            )}
            <div className="profile-copy">
                <p className="eyebrow">Signed in</p>
                <h2>{profile.display_name}</h2>
                {profile.followers !== null && (
                    <p className="muted">{profile.followers.toLocaleString()} followers</p>
                )}
            </div>
        </div>
    );
}

export default ProfileCard;
