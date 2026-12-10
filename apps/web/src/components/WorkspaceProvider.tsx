"use client";

import { createContext, useContext } from "react";
import { useApi } from "@/lib/hooks";
import type { Workspace } from "@/lib/types";
import { isUnreachable, type ApiError } from "@/lib/api";

/** connecting: first request pending · online: API answered · offline: API process not reachable · error: API answered with an error */
export type Connection = "connecting" | "online" | "offline" | "error";

type Ctx = { ws: Workspace | null; error: ApiError | null; loading: boolean; reload: () => void; connection: Connection };
const WorkspaceContext = createContext<Ctx>({ ws: null, error: null, loading: true, reload: () => {}, connection: "connecting" });

/** Global workspace state: health, active dataset and latest run (polled). */
export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const { data, error, loading, reload } = useApi<Workspace>("/workspace", 6000);
  const connection: Connection = error ? (isUnreachable(error) ? "offline" : "error") : data ? "online" : "connecting";
  // When the API is down, never present stale workspace data as current.
  const ws = connection === "offline" ? null : data;
  return <WorkspaceContext.Provider value={{ ws, error, loading, reload, connection }}>{children}</WorkspaceContext.Provider>;
}

export const useWorkspace = () => useContext(WorkspaceContext);
