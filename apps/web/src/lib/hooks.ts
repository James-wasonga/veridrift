"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "./api";

export type Loadable<T> = { data: T | null; error: ApiError | null; loading: boolean; reload: () => void };

type Result<T> = { path: string; data: T | null; error: ApiError | null };

/** Fetch a GET endpoint; optionally poll every `pollMs`. Pass a null path to skip. */
export function useApi<T>(path: string | null, pollMs?: number | null): Loadable<T> {
  const [result, setResult] = useState<Result<T> | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (!path) return;
    let cancelled = false;
    api
      .get<T>(path)
      .then((d) => {
        if (!cancelled) setResult({ path, data: d, error: null });
      })
      .catch((e: ApiError) => {
        // Keep the last good data on a transient polling failure.
        if (!cancelled) setResult((prev) => ({ path, data: prev?.path === path ? prev.data : null, error: e }));
      });
    return () => {
      cancelled = true;
    };
  }, [path, tick]);

  useEffect(() => {
    if (!path || !pollMs) return;
    const id = setInterval(() => setTick((t) => t + 1), pollMs);
    return () => clearInterval(id);
  }, [path, pollMs]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const current = result && result.path === path ? result : null;
  return {
    data: current?.data ?? null,
    error: current?.error ?? null,
    loading: !!path && current === null,
    reload,
  };
}
