import { useEffect, useRef, useState } from "react";
import type { LiveTaskEvent } from "../types";

export function useEventStream(enabled: boolean) {
  const [connected, setConnected] = useState(false);
  const [events, setEvents] = useState<LiveTaskEvent[]>([]);
  const lastIdRef = useRef(0);
  const retryRef = useRef(1000);

  useEffect(() => {
    if (!enabled) {
      setConnected(false);
      return;
    }

    let cancelled = false;
    let source: EventSource | null = null;
    let timer: number | undefined;

    const connect = () => {
      if (cancelled) return;
      const url = `/api/events/stream?last_event_id=${lastIdRef.current}`;
      source = new EventSource(url, { withCredentials: true });

      source.onopen = () => {
        setConnected(true);
        retryRef.current = 1000;
      };

      source.addEventListener("task_event", (ev) => {
        try {
          const parsed = JSON.parse((ev as MessageEvent<string>).data) as LiveTaskEvent;
          if (parsed.id > lastIdRef.current) {
            lastIdRef.current = parsed.id;
          }
          setEvents((prev) => {
            if (prev.some((p) => p.id === parsed.id)) return prev;
            return [parsed, ...prev].slice(0, 100);
          });
        } catch {
          // ignore malformed event payload
        }
      });

      source.onerror = () => {
        setConnected(false);
        source?.close();
        if (!cancelled) {
          const delay = retryRef.current;
          retryRef.current = Math.min(delay * 2, 15000);
          timer = window.setTimeout(connect, delay);
        }
      };
    };

    connect();

    return () => {
      cancelled = true;
      source?.close();
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [enabled]);

  return { connected, events, latestEventId: events[0]?.id ?? 0 };
}
