import { useEffect, useState } from "react";

/**
 * Shows a countdown banner for a scheduled medium-risk transaction.
 * Polls /api/transaction/:id/timer every second.
 * Allows cancellation within the window.
 */
export default function DelayedTxnBanner({ txnId, executeAt, onDone }) {
  const [secondsLeft, setSecondsLeft] = useState(60);
  const [cancelled, setCancelled] = useState(false);
  const [executed, setExecuted] = useState(false);
  const [cancelling, setCancelling] = useState(false);

  useEffect(() => {
    if (!txnId) return;
    const interval = setInterval(async () => {
      try {
        const res = await fetch(`/api/transaction/${txnId}/timer`);
        const data = await res.json();
        if (!data.scheduled) {
          // Already executed or removed
          setExecuted(true);
          clearInterval(interval);
          if (onDone) onDone();
          return;
        }
        if (data.cancelled) {
          setCancelled(true);
          clearInterval(interval);
          return;
        }
        setSecondsLeft(data.seconds_left);
        if (data.seconds_left === 0) {
          setExecuted(true);
          clearInterval(interval);
          if (onDone) onDone();
        }
      } catch {}
    }, 1000);
    return () => clearInterval(interval);
  }, [txnId]);

  const cancel = async () => {
    setCancelling(true);
    try {
      const res = await fetch(`/api/transaction/${txnId}/cancel`, {
        method: "POST",
      });
      if (res.ok) {
        setCancelled(true);
        if (onDone) onDone();
      }
    } finally {
      setCancelling(false);
    }
  };

  if (cancelled) {
    return (
      <div className="rounded border border-gray-300 bg-gray-50 p-3 text-xs text-gray-600">
        Transaction cancelled.
      </div>
    );
  }

  if (executed) {
    return (
      <div className="rounded border border-green-300 bg-green-50 p-3 text-xs text-green-800">
        Transaction executed after delay window.
      </div>
    );
  }

  // Progress bar: fraction of 60s remaining
  const pct = Math.round((secondsLeft / 60) * 100);

  return (
    <div className="rounded border border-yellow-300 bg-yellow-50 p-3 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-yellow-900">
          Delayed Release — executes in {secondsLeft}s
        </span>
        <button
          onClick={cancel}
          disabled={cancelling || secondsLeft === 0}
          className="text-xs px-2 py-1 rounded bg-red-600 hover:bg-red-700 text-white disabled:opacity-50"
        >
          {cancelling ? "..." : "Cancel"}
        </button>
      </div>
      <div className="w-full bg-yellow-200 rounded-full h-1.5">
        <div
          className="h-1.5 rounded-full bg-yellow-600 transition-all duration-1000"
          style={{ width: `${pct}%` }}
        />
      </div>
      <p className="text-[10px] text-yellow-700">
        Medium-risk transaction scheduled. You have 60 seconds to cancel.
      </p>
    </div>
  );
}
