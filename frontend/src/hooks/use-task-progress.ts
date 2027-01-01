"use client";

import { useEffect, useRef, useState } from "react";

type ProgressEvent = { progress?: number; message?: string; status?: string };

/** SSE is the fast path; reconciliation also recovers missed terminal events. */
export function useTaskProgress<T>({ taskId, active, refresh, onProgress, onClip }: {
  taskId: string;
  active: boolean;
  refresh: () => Promise<unknown>;
  onProgress: (event: ProgressEvent) => void;
  onClip: (clip: T) => void;
}) {
  const callbacks = useRef({ refresh, onProgress, onClip });
  callbacks.current = { refresh, onProgress, onClip };
  const [reconnecting, setReconnecting] = useState(false);

  useEffect(() => {
    if (!active || !taskId) {
      setReconnecting(false);
      return;
    }
    let disposed = false;
    let refreshing = false;
    let connected = false;
    let lastRefresh = Date.now();
    const reconcile = async () => {
      if (disposed || refreshing) return;
      refreshing = true;
      lastRefresh = Date.now();
      try { await callbacks.current.refresh(); }
      catch { /* Keep retrying; a transport failure is not a failed generation. */ }
      finally { refreshing = false; }
    };
    const source = new EventSource(`/api/tasks/${taskId}/progress`);
    source.onopen = () => {
      connected = true;
      setReconnecting(false);
    };
    source.onerror = () => {
      connected = false;
      setReconnecting(true);
      void reconcile();
      // Leave the source open so the browser reconnects with its retry policy.
    };
    const read = (event: Event) => {
      try {
        const data = JSON.parse((event as MessageEvent<string>).data);
        return data && typeof data === "object" ? data : null;
      } catch { void reconcile(); return null; }
    };
    const progress = (event: Event) => {
      const data = read(event);
      if (!data) return;
      callbacks.current.onProgress(data);
      if (["completed", "cancelled", "error"].includes(data.status)) void reconcile();
    };
    source.addEventListener("status", progress);
    source.addEventListener("progress", progress);
    source.addEventListener("clip_ready", (event) => {
      const data = read(event);
      if (data?.clip) callbacks.current.onClip(data.clip as T);
    });
    source.addEventListener("close", () => {
      source.close();
      void reconcile();
    });
    // Poll every 5s only while the stream is down; a live one needs a rare safety check.
    const timer = window.setInterval(() => {
      if (!connected || Date.now() - lastRefresh >= 30_000) void reconcile();
    }, 5000);
    const onVisible = () => { if (document.visibilityState === "visible") void reconcile(); };
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("online", onVisible);
    return () => {
      disposed = true;
      source.close();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("online", onVisible);
    };
  }, [taskId, active]);
  return { reconnecting };
}
