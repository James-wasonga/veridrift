"use client";

import { useWorkspace } from "@/components/WorkspaceProvider";
import { ErrorNotice, LoadingBlock, PageHeader, Section, EmptyState } from "@/components/ui";

export default function OverviewPage() {
  const { ws, error, loading, reload } = useWorkspace();
  return (
    <div className="mx-auto max-w-[1280px]">
      <PageHeader title="Research overview" description="Dataset coverage, run state and forecast distribution for the frozen market." />
      <ErrorNotice error={error} onRetry={reload} />
      <Section title="Service status">
        {loading && !ws ? (
          <LoadingBlock rows={3} />
        ) : ws ? (
          <EmptyState title={ws.dataset ? `Dataset ${ws.dataset.name} ready` : "No dataset imported yet"}>
            API {ws.health.status}; LLM provider {ws.health.llm.provider} ({ws.health.llm.configured ? "configured" : "not configured"}).
          </EmptyState>
        ) : null}
      </Section>
    </div>
  );
}
