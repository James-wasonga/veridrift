"use client";

import { createContext, useContext } from "react";
import { useApi } from "@/lib/hooks";
import type { Workspace } from "@/lib/types";
import type { ApiError } from "@/lib/api";

type Ctx = { ws: Workspace | null; error: ApiError | null; loading: boolean; reload: () => void };
const WorkspaceContext = createContext<Ctx>({ ws: null, error: null, loading: true, reload: () => {} });

/** Global workspace state: health, active dataset and latest run (polled). */
export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const { data, error, loading, reload } = useApi<Workspace>("/workspace", 6000);
  return <WorkspaceContext.Provider value={{ ws: data, error, loading, reload }}>{children}</WorkspaceContext.Provider>;
}

export const useWorkspace = () => useContext(WorkspaceContext);
