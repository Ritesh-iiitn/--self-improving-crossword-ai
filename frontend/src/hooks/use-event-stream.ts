"use client";

import { useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";
import type { BackendEvent } from "@/lib/types";

const EVENT_TYPES = [
  "agent.started",
  "agent.progress",
  "agent.completed",
  "agent.failed",
  "puzzle.generated",
  "puzzle.validated",
  "simulation.started",
  "simulation.completed",
  "training.round.completed",
  "optimizer.updated",
  "workflow.started",
  "workflow.stopping",
  "workflow.completed",
  "workflow.stopped",
  "workflow.failed",
];

export type ConnectionState = "connecting" | "connected" | "offline";

export function useEventStream(onEvent?: (event: BackendEvent) => void) {
  const [connection, setConnection] = useState<ConnectionState>("connecting");
  const [lastEvent, setLastEvent] = useState<BackendEvent | null>(null);

  useEffect(() => {
    let source: EventSource | null = null;
    let closed = false;

    const connect = () => {
      if (closed) return;
      setConnection("connecting");
      source = new EventSource(`${API_BASE}/api/events`);

      source.onopen = () => {
        if (!closed) setConnection("connected");
      };

      const handle = (raw: MessageEvent) => {
        try {
          const parsed = JSON.parse(raw.data) as BackendEvent;
          setLastEvent(parsed);
          onEvent?.(parsed);
        } catch {
          // ignore malformed keep-alive payload
        }
      };

      for (const evt of EVENT_TYPES) {
        source.addEventListener(evt, handle);
      }

      source.onerror = () => {
        if (!closed) {
          setConnection("offline");
        }
      };
    };

    connect();
    return () => {
      closed = true;
      source?.close();
    };
  }, [onEvent]);

  return { connection, lastEvent };
}
