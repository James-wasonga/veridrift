"use client";

import { useCallback, useEffect, useState } from "react";
import clsx from "clsx";
import * as Dialog from "@radix-ui/react-dialog";
import { KeyRound, LockKeyhole, X } from "lucide-react";
import { api, ApiError, getAccessKey, setAccessKey } from "@/lib/api";
import { Button, Notice, Tip, inputClass } from "./ui";
import { useWorkspace } from "./WorkspaceProvider";

/** Event other components dispatch (e.g. from a 401 error) to open the access key dialog. */
export const OPEN_ACCESS_EVENT = "veridrift:open-access";
export const openAccessDialog = () => window.dispatchEvent(new Event(OPEN_ACCESS_EVENT));

type Role = "local" | "admin" | "judge" | "public" | "invalid";
type Session = { auth_required: boolean; role: Role; permissions: string[] };

const ROLE_LABEL: Record<Role, string> = {
  local: "Local operator",
  admin: "Admin access",
  judge: "Judge access",
  public: "Read-only",
  invalid: "Key rejected",
};

/**
 * Access key control for deployments with REQUIRE_AUTH=true. The key a judge or admin enters is kept only in
 * this tab's sessionStorage and sent as X-Veridrift-Key on same-origin API calls; no key is ever built into
 * the frontend bundle. Hidden when the API does not require authentication (local development).
 */
export function AccessKeyControl() {
  const { ws } = useWorkspace();
  const authRequired = ws?.health.auth_required ?? false;
  const [open, setOpen] = useState(false);
  const [session, setSession] = useState<Session | null>(null);
  const [value, setValue] = useState("");
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const probe = useCallback(async () => {
    try {
      setSession(await api.get<Session>("/auth/session"));
    } catch {
      setSession(null);
    }
  }, []);

  useEffect(() => {
    if (!authRequired) return;
    let cancelled = false;
    api
      .get<Session>("/auth/session")
      .then((s) => !cancelled && setSession(s))
      .catch(() => !cancelled && setSession(null));
    return () => {
      cancelled = true;
    };
  }, [authRequired]);

  useEffect(() => {
    const onOpen = () => setOpen(true);
    window.addEventListener(OPEN_ACCESS_EVENT, onOpen);
    return () => window.removeEventListener(OPEN_ACCESS_EVENT, onOpen);
  }, []);

  if (!authRequired) return null;

  const role: Role = session?.role ?? (getAccessKey() ? "invalid" : "public");
  const unlocked = role === "admin" || role === "judge";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const key = value.trim();
    if (!key) return;
    setChecking(true);
    setError(null);
    const previous = getAccessKey();
    setAccessKey(key);
    try {
      const s = await api.get<Session>("/auth/session");
      if (s.role === "admin" || s.role === "judge") {
        setSession(s);
        setValue("");
        setOpen(false);
      } else {
        setAccessKey(previous);
        setError("That key was not accepted. Check it and try again.");
      }
    } catch (err) {
      setAccessKey(previous);
      setError(err instanceof ApiError && err.code === "rate_limited" ? "Too many attempts. Wait a minute and try again." : "Could not verify the key right now.");
    } finally {
      setChecking(false);
    }
  }

  function signOut() {
    setAccessKey(null);
    setSession(null);
    void probe();
  }

  return (
    <Dialog.Root open={open} onOpenChange={(o) => { setOpen(o); if (!o) { setError(null); setValue(""); } }}>
      <Tip content={unlocked ? `${ROLE_LABEL[role]} for this browser tab. Click to manage.` : "Read-only. Enter a judge or admin access key to run research and submit scenarios."} side="bottom">
        <Dialog.Trigger asChild>
          <button
            type="button"
            className={clsx(
              "inline-flex h-8 shrink-0 items-center gap-2 rounded-md border px-2.5 text-[12.5px] font-medium",
              unlocked ? "border-teal/40 bg-teal-soft text-teal" : "border-line bg-surface-2 text-ink-2 hover:bg-subtle",
            )}
            aria-label={`Access: ${ROLE_LABEL[role]}. Manage access key.`}
          >
            {unlocked ? <KeyRound className="size-3.5" aria-hidden="true" /> : <LockKeyhole className="size-3.5" aria-hidden="true" />}
            <span className="hidden sm:inline">{unlocked ? ROLE_LABEL[role] : "Access key"}</span>
          </button>
        </Dialog.Trigger>
      </Tip>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[60] bg-overlay" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-[61] w-[min(440px,92vw)] -translate-x-1/2 -translate-y-1/2 rounded-xl border border-line bg-surface p-5 shadow-xl focus:outline-none">
          <div className="flex items-start justify-between gap-3">
            <Dialog.Title className="text-[16px] font-semibold text-ink">Access key</Dialog.Title>
            <Dialog.Close className="grid size-8 place-items-center rounded-md text-muted hover:bg-subtle hover:text-ink" aria-label="Close">
              <X className="size-4" aria-hidden="true" />
            </Dialog.Close>
          </div>
          <Dialog.Description className="mt-1.5 text-[13.5px] leading-relaxed text-muted">
            Everyone can browse results. A <strong className="text-ink">judge</strong> key lets you start research runs and submit Shock Lab
            scenarios; an <strong className="text-ink">admin</strong> key also imports datasets. The key stays in this browser tab only and is
            cleared when you close it.
          </Dialog.Description>
          {unlocked ? (
            <div className="mt-4 space-y-3">
              <Notice tone="good">Signed in with {ROLE_LABEL[role].toLowerCase()}.</Notice>
              <div className="flex justify-end gap-2">
                <Button variant="secondary" onClick={signOut}>Remove key</Button>
                <Dialog.Close asChild><Button>Done</Button></Dialog.Close>
              </div>
            </div>
          ) : (
            <form onSubmit={submit} className="mt-4 space-y-3">
              <label className="block text-[13px] font-medium text-ink-2" htmlFor="vd-access-key">Judge or admin key</label>
              <input
                id="vd-access-key"
                type="password"
                autoComplete="off"
                spellCheck={false}
                value={value}
                onChange={(e) => setValue(e.target.value)}
                className={inputClass}
                placeholder="Paste the key you were given"
                autoFocus
              />
              {error && <Notice tone="risk">{error}</Notice>}
              <div className="flex justify-end gap-2">
                <Dialog.Close asChild><Button type="button" variant="secondary">Cancel</Button></Dialog.Close>
                <Button type="submit" loading={checking} disabled={!value.trim()}>Unlock</Button>
              </div>
            </form>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
