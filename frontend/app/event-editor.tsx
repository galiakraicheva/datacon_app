"use client";

import { X } from "lucide-react";
import { useLayoutEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { recordNames, recordsPath } from "./event-data";
import type { EditorState, Field, Owner, Values } from "./event-data";

export type Save = (
  path: string, method: string, body?: Values | { changes: Values } | { completed: boolean }, message?: string,
) => Promise<void>;

export function Dialog({
  title, onClose, busy, children,
}: {
  title: string; onClose: () => void; busy: boolean; children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);

  useLayoutEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  return (
    <dialog
      className="event-dialog"
      ref={ref}
      aria-labelledby="dialog-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
    >
      <div className="dialog-heading">
        <h2 id="dialog-title">{title}</h2>
        <button type="button" className="event-icon" aria-label="Close dialog" disabled={busy} onClick={onClose}>
          <X size={20} aria-hidden="true" />
        </button>
      </div>
      {children}
    </dialog>
  );
}

function OwnerField({ owners, selection, onChange }: {
  owners: Owner[]; selection: number[]; onChange: (selection: number[]) => void;
}) {
  return (
    <fieldset className="owner-field">
      <legend>Owners</legend>
      <label className="sr-only" htmlFor="record-owner">Add an owner to this record</label>
      <select id="record-owner" value="" onChange={(event) => onChange([...selection, Number(event.target.value)])}>
        <option value="" disabled>{owners.length ? "Select an owner" : "No owners yet"}</option>
        {owners.filter(({ id }) => !selection.includes(id)).map((owner) => (
          <option value={owner.id} key={owner.id}>{owner.name}</option>
        ))}
      </select>
      {!!selection.length && (
        <ul className="owner-chips">
          {selection.map((id) => {
            const owner = owners.find((item) => item.id === id);
            if (!owner) return null;
            return (
              <li key={id}>
                <button type="button" aria-label={`Remove ${owner.name}`} onClick={() => onChange(selection.filter((item) => item !== id))}>
                  {owner.name} <X size={14} aria-hidden="true" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </fieldset>
  );
}

export function RecordEditor({ editor, fields, owners, save, close }: {
  editor: EditorState; fields: Field[]; owners: Owner[]; save: Save; close: () => void;
}) {
  const { area, record } = editor;
  const [draft, setDraft] = useState<Values>({});
  const values = { ...record?.data, ...draft };
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const itemName = recordNames[area];

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (record) {
        const changes = Object.fromEntries(Object.entries(draft).filter(
          ([key, value]) => JSON.stringify(value) !== JSON.stringify(record.data[key]),
        ));
        if (Object.keys(changes).length) {
          await save(recordsPath(area, record.id), "PATCH", { changes });
        }
      } else {
        await save(recordsPath(area), "POST", draft);
      }
      close();
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog title={`${record ? "Edit" : "Add"} ${itemName}`} busy={busy} onClose={close}>
      <form className="event-form" onSubmit={(event) => void submit(event)}>
        <fieldset className="event-fields" disabled={busy}>
          <legend className="sr-only">{itemName} fields</legend>
          {fields.map((field) => {
            const { key, kind, label, required, choices } = field;
            const update = (value: Values[string]) => setDraft((current) => ({ ...current, [key]: value }));
            const current = values[key];
            const value = typeof current === "string" || typeof current === "number" ? current : "";
            const id = `editor-${key}`;
            if (kind === "owners") {
              return <OwnerField key={key} owners={owners} selection={Array.isArray(current) ? current : []} onChange={update} />;
            }
            return (
              <label key={key} className={kind === "long" || key === "title" ? "full-field" : undefined} htmlFor={id}>
                {label}
                {kind === "choice" ? (
                  <select id={id} value={value} required={required} onChange={(event) => update(event.target.value || null)}>
                    <option value="">Select…</option>
                    {choices.map((choice) => <option key={choice}>{choice}</option>)}
                  </select>
                ) : kind === "long" ? (
                  <textarea id={id} value={value} rows={3} maxLength={10000} required={required}
                    onChange={(event) => update(event.target.value || null)} />
                ) : (
                  <input id={id} value={value} required={required}
                    type={kind === "count" || kind === "money" ? "number" : kind === "date" ? "date" : "text"}
                    step={kind === "money" ? "0.01" : kind === "count" ? "1" : undefined}
                    min={kind === "count" ? 0 : undefined}
                    max={kind === "count" ? 2147483647 : undefined}
                    maxLength={kind === "text" ? 10000 : undefined}
                    onChange={(event) => {
                      const input = event.target.value;
                      update(input === "" ? null : kind === "count" ? Number(input) : input);
                    }} />
                )}
              </label>
            );
          })}
        </fieldset>
        {error && <p className="action-error" role="alert">{error}</p>}
        <div className="dialog-actions">
          <button type="button" className="event-button secondary" disabled={busy} onClick={close}>Cancel</button>
          <button type="submit" className="event-button" disabled={busy}>{busy ? "Saving…" : "Save changes"}</button>
        </div>
      </form>
    </Dialog>
  );
}

export function OwnerEditor({ owners, save, close }: { owners: Owner[]; save: Save; close: () => void }) {
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await save(id ? `/api/event/owners/${id}` : "/api/event/owners", id ? "PUT" : "POST", { name });
      close();
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog title="Manage owners" busy={busy} onClose={close}>
      <form className="event-form" onSubmit={(event) => void submit(event)}>
        <fieldset className="event-fields" disabled={busy}>
          <legend className="sr-only">Owner details</legend>
          <label className="full-field" htmlFor="manage-owner">
            Owner
            <select id="manage-owner" value={id} onChange={(event) => {
              const selected = event.target.value;
              setId(selected);
              setName(owners.find((owner) => String(owner.id) === selected)?.name ?? "");
              setError("");
            }}>
              <option value="">Add an owner</option>
              {owners.map((owner) => <option key={owner.id} value={owner.id}>{owner.name}</option>)}
            </select>
          </label>
          <label className="full-field" htmlFor="owner-name">
            Name
            <input id="owner-name" value={name} onChange={(event) => setName(event.target.value)} required maxLength={100} />
          </label>
        </fieldset>
        {error && <p className="action-error" role="alert">{error}</p>}
        <div className="dialog-actions">
          <button type="button" className="event-button secondary" disabled={busy} onClick={close}>Cancel</button>
          <button type="submit" className="event-button" disabled={busy}>{busy ? "Saving…" : id ? "Save name" : "Add owner"}</button>
        </div>
      </form>
    </Dialog>
  );
}
