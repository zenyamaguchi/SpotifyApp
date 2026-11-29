import { useEffect, useRef, useState } from "react";
import { getListeningSummary, type ListeningSummary, type TimeRange } from "../services/api";

type ListeningSummaryCardProps = {
    timeRange: TimeRange;
};

type Status = "loading" | "ready" | "unavailable" | "empty" | "busy" | "error";

function statusFrom(result: ListeningSummary): Status {
    if (result.available) {
        return "ready";
    }
    if (result.reason === "unconfigured") {
        return "unavailable";
    }
    if (result.reason === "empty") {
        return "empty";
    }
    if (result.reason === "busy") {
        return "busy";
    }
    return "error";
}

export default function ListeningSummaryCard({ timeRange }: ListeningSummaryCardProps) {
    const [status, setStatus] = useState<Status>("loading");
    const [result, setResult] = useState<ListeningSummary | null>(null);
    const requestId = useRef(0);

    useEffect(() => {
        const id = ++requestId.current;
        setStatus("loading");

        getListeningSummary(timeRange)
            .then((data) => {
                if (id !== requestId.current) {
                    return;
                }
                setResult(data);
                setStatus(statusFrom(data));
            })
            .catch(() => {
                if (id !== requestId.current) {
                    return;
                }
                setResult(null);
                setStatus("error");
            });
    }, [timeRange]);

    function regenerate() {
        const id = ++requestId.current;
        setStatus("loading");

        getListeningSummary(timeRange, true)
            .then((data) => {
                if (id !== requestId.current) {
                    return;
                }
                setResult(data);
                setStatus(statusFrom(data));
            })
            .catch(() => {
                if (id !== requestId.current) {
                    return;
                }
                setResult(null);
                setStatus("error");
            });
    }

    const showRetry = status === "ready" || status === "error" || status === "busy";

    return (
        <div className="summary-block" aria-live="polite">
            <div className="summary-head">
                <p className="summary-kicker">Listening summary</p>
                {showRetry && (
                    <button type="button" className="button compact" onClick={regenerate}>
                        Regenerate
                    </button>
                )}
            </div>
            {status === "loading" && <p className="status">Writing a short take on this range…</p>}
            {status === "ready" && result?.title && result.summary && (
                <>
                    <h3 className="summary-title">{result.title}</h3>
                    <p className="summary-copy">{result.summary}</p>
                </>
            )}
            {status === "unavailable" && (
                <p className="status">
                    A listening summary shows up here once an LLM API key is set on the server.
                </p>
            )}
            {status === "empty" && (
                <p className="status">Not enough listening history in this range to write a summary yet.</p>
            )}
            {status === "busy" && (
                <p className="status">Gemini is busy right now. Try Regenerate in a minute.</p>
            )}
            {status === "error" && (
                <p className="status">
                    Couldn't write a summary just now.
                    {result?.detail ? ` ${result.detail}` : " Try again in a moment."}
                </p>
            )}
        </div>
    );
}
