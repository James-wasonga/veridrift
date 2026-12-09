"use client";

import { useWorkspace } from "@/components/WorkspaceProvider";

/** The run whose results the screens display: latest completed baseline run. */
export function useCurrentRunId(): { runId: string | null; ready: boolean } {
  const { ws } = useWorkspace();
  return { runId: ws?.latest_completed_run?.id ?? null, ready: !!ws };
}
