import { useState } from "react";

type ArtworkProps = {
    src: string | null;
    name: string;
    shape: "circle" | "square";
};

export default function Artwork({ src, name, shape }: ArtworkProps) {
    const [hidden, setHidden] = useState(false);
    const className = shape === "circle" ? "artwork circle" : "artwork square";

    if (!src || hidden) {
        return (
            <span className={`${className} fallback`} aria-hidden="true">
                {name.slice(0, 1).toUpperCase()}
            </span>
        );
    }

    return (
        <img
            className={className}
            src={src}
            alt=""
            onError={() => setHidden(true)}
        />
    );
}
