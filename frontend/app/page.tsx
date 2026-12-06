"use client";

import { ListChecks, UserRoundCog } from "lucide-react";
import Link from "next/link";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { recordNames, recordsPath, request, sections } from "./event-data";
import type { Area, EditorState, EventData, EventRecord, Section, Snapshot } from "./event-data";
import { Dialog, OwnerEditor, RecordEditor } from "./event-editor";
import type { Save } from "./event-editor";
import { AddButton, BudgetTotals, Overview, RecordList, TaskView, TicketGuidance } from "./event-views";
import "./event.css";

export default function DataConPage() {
  const [active, setActive] = useState<Section>("overview");
  const [data, setData] = useState<EventData | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [editor, setEditor] = useState<EditorState | null>(null);
  const [manageOwners, setManageOwners] = useState(false);
  const [deletion, setDeletion] = useState<{ area: Area; record: EventRecord } | null>(null);
  const [pending, setPending] = useState(false);
  const [actionError, setActionError] = useState("");
  const [deleteError, setDeleteError] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const mainHeading = useRef<HTMLHeadingElement>(null);
  const dialogOpener = useRef<HTMLButtonElement>(null);
  const saving = useRef(false);
  const dialogOpen = Boolean(editor || manageOwners || deletion);

  useLayoutEffect(() => {
    if (dialogOpen || !dialogOpener.current) return;
    const opener = dialogOpener.current;
    dialogOpener.current = null;
    if (opener.isConnected && !opener.disabled) opener.focus({ preventScroll: true });
    else mainHeading.current?.focus();
  }, [dialogOpen]);

  useEffect(() => {
    function readSection() {
      const hash = window.location.hash.slice(1);
      const section = Object.hasOwn(sections, hash) ? hash as Section : "overview";
      setActive(section);
      setActionError("");
    }
    readSection();
    window.addEventListener("hashchange", readSection);
    return () => window.removeEventListener("hashchange", readSection);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    request<EventData>("/api/event", { signal: controller.signal }).then(
      (event) => { if (!controller.signal.aborted) setData(event); },
      () => { if (!controller.signal.aborted) setLoadError(true); },
    );
    return () => controller.abort();
  }, [attempt]);

  const save: Save = async (path, method, body, message = "Changes saved.") => {
    if (saving.current) throw new Error("Wait for the current change to save and try again.");
    saving.current = true;
    setAnnouncement("");
    try {
      const snapshot = await request<Snapshot>(path, {
        method,
        ...(body && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
      });
      setData((current) => current && { fields: current.fields, ...snapshot });
      setAnnouncement(message);
    } finally {
      saving.current = false;
    }
  };

  function navigate() {
    window.scrollTo(0, 0);
  }

  function openEditor(nextEditor: EditorState, opener: HTMLButtonElement) {
    dialogOpener.current = opener;
    setEditor(nextEditor);
  }

  function closeDialog() {
    setEditor(null);
    setManageOwners(false);
    setDeletion(null);
  }

  function remove(area: Area, record: EventRecord, opener: HTMLButtonElement) {
    dialogOpener.current = opener;
    setDeleteError("");
    setDeletion({ area, record });
  }

  async function confirmDelete() {
    if (!deletion || pending) return;
    setPending(true);
    setDeleteError("");
    try {
      await save(recordsPath(deletion.area, deletion.record.id), "DELETE", undefined, "Record deleted.");
      closeDialog();
    } catch (error) {
      setDeleteError((error as Error).message);
    } finally {
      setPending(false);
    }
  }

  async function toggle(area: "weekly" | "post", record: EventRecord) {
    if (pending) return;
    setPending(true);
    setActionError("");
    const completed = record.data.status !== "Done";
    try {
      await save(
        recordsPath(area, record.id), "PATCH", { completed }, completed ? "Task completed." : "Task reopened.",
      );
      requestAnimationFrame(() => {
        if (document.activeElement === document.body) mainHeading.current?.focus();
      });
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="event-shell">
      <a className="skip-link" href="#event-main" onClick={(event) => {
        event.preventDefault();
        mainHeading.current?.focus();
      }}>Skip to content</a>
      <aside className="event-sidebar">
        <a className="event-brand" href="#overview" onClick={navigate}>
          <span className="brand-icon"><ListChecks size={22} aria-hidden="true" /></span>
          <span>DataCon 2027</span>
        </a>
        <nav className="event-nav" aria-label="Event areas">
          {Object.entries(sections).map(([key, { label, icon: Icon }]) => (
            <a key={key} href={`#${key}`} aria-current={active === key ? "page" : undefined} onClick={navigate}>
              <Icon size={18} aria-hidden="true" /> {label}
            </a>
          ))}
        </nav>
        <div className="event-sidebar-footer">
          <button type="button" disabled={!data} onClick={(event) => {
            dialogOpener.current = event.currentTarget;
            setManageOwners(true);
          }}>
            <UserRoundCog size={18} aria-hidden="true" /> Manage owners
          </button>
          <Link href="/todos"><ListChecks size={18} aria-hidden="true" /> Personal todos</Link>
        </div>
      </aside>

      <main className="event-main" id="event-main">
        <div className="event-heading">
          <h1 tabIndex={-1} ref={mainHeading}>{sections[active].label}</h1>
          {data && active !== "overview" && <AddButton area={active} edit={openEditor} />}
        </div>
        <p className="sr-only" role="status">{announcement}</p>
        {actionError && <p className="action-error" role="alert">{actionError}</p>}
        {loadError ? (
          <div className="event-empty">
            <p role="alert">Couldn’t load the event workspace.</p>
            <button type="button" className="event-button secondary" onClick={() => {
              setLoadError(false);
              setAttempt((value) => value + 1);
            }}>Try again</button>
          </div>
        ) : !data ? (
          <p className="event-empty" role="status">Loading event workspace…</p>
        ) : active === "overview" ? (
          <Overview data={data} edit={openEditor} />
        ) : active === "weekly" || active === "post" ? (
          <TaskView key={active} data={data} area={active} edit={openEditor} busy={pending}
            remove={(record, opener) => remove(active, record, opener)} toggle={(record) => void toggle(active, record)} />
        ) : (
          <>
            {active === "budget" && (
              <section className="event-panel" aria-labelledby="cash-totals">
                <h2 id="cash-totals">Cash budget totals</h2>
                <BudgetTotals budget={data.summary.budget} />
              </section>
            )}
            {active === "tickets" && <TicketGuidance data={data} edit={openEditor} />}
            <RecordList key={active} records={data.records[active]} fields={data.fields[active]}
              area={active} owners={data.owners} edit={openEditor}
              remove={(record, opener) => remove(active, record, opener)} busy={pending} />
          </>
        )}
      </main>

      {editor && data && <RecordEditor editor={editor} fields={data.fields[editor.area]} owners={data.owners}
        save={save} close={closeDialog} />}
      {manageOwners && data && <OwnerEditor owners={data.owners} save={save} close={closeDialog} />}
      {deletion && (
        <Dialog title={`Delete ${recordNames[deletion.area]}?`} busy={pending} onClose={closeDialog}>
          <div className="event-form">
            <p className="delete-title">{deletion.record.data.title}</p>
            {deleteError && <p className="action-error" role="alert">{deleteError}</p>}
            <div className="dialog-actions">
              <button type="button" className="event-button secondary" disabled={pending} onClick={closeDialog}>Cancel</button>
              <button type="button" className="event-button destructive" disabled={pending} onClick={() => void confirmDelete()}>
                {pending ? "Deleting…" : "Delete"}
              </button>
            </div>
          </div>
        </Dialog>
      )}
    </div>
  );
}
