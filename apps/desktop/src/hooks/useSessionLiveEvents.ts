/**
 * Live session events over WebSocket with automatic reconnection.
 *
 * Events are merged into the cached timeline (deduplicated by sequence) and trigger a
 * refresh of the session detail and measurements. While the socket is down the caller
 * falls back to polling (see ``connected``).
 */
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/services/auth-store";
import { apiBase } from "@/services/api-client";
import { qk } from "@/services/queries";
import type { SessionEvent } from "@/types/api";

export function useSessionLiveEvents(sessionId: string): { connected: boolean } {
  const qc = useQueryClient();
  const token = useAuth((s) => s.accessToken);
  const [connected, setConnected] = useState(false);
  const lastSeq = useRef(0);

  useEffect(() => {
    if (!token) return;
    let socket: WebSocket | null = null;
    let closed = false;
    let retry = 0;
    let timer: number | undefined;

    const connect = () => {
      const cached = qc.getQueryData<SessionEvent[]>(qk.events(sessionId)) ?? [];
      lastSeq.current = cached.reduce((m, e) => Math.max(m, e.sequence), lastSeq.current);
      socket = new WebSocket(`${apiBase().replace(/^http/, "ws")}/ws/sessions/${sessionId}`);
      socket.onopen = () => {
        socket?.send(JSON.stringify({ type: "auth", token: useAuth.getState().accessToken, after: lastSeq.current }));
      };
      socket.onmessage = (msg) => {
        const data = JSON.parse(String(msg.data)) as { type: string; event?: SessionEvent };
        if (data.type === "ready") {
          retry = 0;
          setConnected(true);
          return;
        }
        if (data.type !== "event" || !data.event) return;
        const event = data.event;
        lastSeq.current = Math.max(lastSeq.current, event.sequence);
        qc.setQueryData<SessionEvent[]>(qk.events(sessionId), (prev = []) =>
          prev.some((e) => e.sequence === event.sequence) ? prev : [...prev, event].sort((a, b) => a.sequence - b.sequence),
        );
        void qc.invalidateQueries({ queryKey: qk.session(sessionId), exact: true });
        if (event.event_type === "measurement.recorded") void qc.invalidateQueries({ queryKey: qk.measurements(sessionId) });
        if (event.event_type === "report.generated") void qc.invalidateQueries({ queryKey: qk.report(sessionId) });
      };
      socket.onclose = () => {
        setConnected(false);
        if (closed) return;
        retry += 1;
        timer = window.setTimeout(connect, Math.min(1000 * 2 ** retry, 15_000));
      };
      socket.onerror = () => socket?.close();
    };
    connect();
    return () => {
      closed = true;
      window.clearTimeout(timer);
      socket?.close();
    };
  }, [sessionId, token, qc]);

  return { connected };
}
