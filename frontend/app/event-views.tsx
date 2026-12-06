"use client";

import { Check, Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";
import { useState } from "react";
import type { MouseEventHandler, ReactNode } from "react";
import {
  euro, numberFormat, recordNames, showValue,
} from "./event-data";
import type {
  Area, EditRecord, EventData, EventRecord, Field, Owner, Summary,
} from "./event-data";

function ValuesList({ items, className }: { items: [string, ReactNode][]; className?: string }) {
  return (
    <dl className={className ?? "value-list"}>
      {items.map(([label, value]) => (
        <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
      ))}
    </dl>
  );
}

export function BudgetTotals({ budget }: { budget: Summary["budget"] }) {
  return (
    <table className="budget-totals">
      <thead><tr><th scope="col">EUR</th><th scope="col">Planned</th><th scope="col">Actual</th></tr></thead>
      <tbody>
        {([
          ["Income", budget.planned_income, budget.actual_income],
          ["Expenses", budget.planned_expense, budget.actual_expense],
          ["Net", budget.planned_net, budget.actual_net],
        ] as const).map(([label, planned, actual]) => (
          <tr key={label}><th scope="row">{label}</th><td>{euro.format(Number(planned))}</td><td>{euro.format(Number(actual))}</td></tr>
        ))}
      </tbody>
    </table>
  );
}

export function AddButton({ area, edit }: { area: Area; edit: EditRecord }) {
  return (
    <button className="event-button" type="button" onClick={(event) => edit({ area }, event.currentTarget)}>
      <Plus size={17} aria-hidden="true" /> Add {recordNames[area]}
    </button>
  );
}

function EditButton({ label, onClick }: { label: string; onClick: MouseEventHandler<HTMLButtonElement> }) {
  return (
    <button type="button" className="event-icon" aria-label={`Edit ${label}`} onClick={onClick}>
      <Pencil size={17} aria-hidden="true" />
    </button>
  );
}

function NotesPanel({ area, title, records, edit }: {
  area: "meeting" | "assumptions" | "ticket_notes"; title: string; records: EventRecord[]; edit: EditRecord;
}) {
  const panelTitle = `section-${area}`;
  return (
    <section className="event-panel" aria-labelledby={panelTitle}>
      <div className="panel-heading">
        <h2 id={panelTitle}>{title}</h2>
        <AddButton area={area} edit={edit} />
      </div>
      {records.length ? (
        <ul className="event-notes">
          {records.map((record) => (
            <li key={record.id}>
              {area === "meeting" && <span className="duration">{record.data.minutes != null ? `${record.data.minutes} min` : "—"}</span>}
              <p>{String(record.data.title)}</p>
              <EditButton label={String(record.data.title)} onClick={(event) => edit({ area, record }, event.currentTarget)} />
            </li>
          ))}
        </ul>
      ) : <p className="muted">No entries yet.</p>}
    </section>
  );
}

function AttendanceTargets({ data, edit }: { data: EventData; edit: EditRecord }) {
  const target = data.records.targets[0];
  return (
    <section className="event-panel" aria-labelledby="attendance-targets">
      <div className="panel-heading">
        <h2 id="attendance-targets">Attendance targets</h2>
        {target
          ? <EditButton label="attendance targets" onClick={(event) => edit({ area: "targets", record: target }, event.currentTarget)} />
          : <AddButton area="targets" edit={edit} />}
      </div>
      <ValuesList items={data.fields.targets.map((field) => [field.label, showValue(target?.data[field.key], field)])} />
    </section>
  );
}

export function Overview({ data, edit }: { data: EventData; edit: EditRecord }) {
  const { tasks, attendance, budget } = data.summary;
  return (
    <>
      <div className="summary-grid">
        <section className="event-panel" aria-labelledby="weekly-progress">
          <h2 id="weekly-progress">Weekly tasks</h2>
          <div className="headline-metric">
            <strong>{numberFormat.format(tasks.completion_percent)}%</strong>
            <span>complete</span>
          </div>
          <progress value={tasks.done} max={tasks.total || 1} aria-label="Weekly task completion" />
          <ValuesList items={[
            ["Total tasks", tasks.total], ["Done", tasks.done], ["Blocked", tasks.blocked],
            ["Open critical", tasks.critical_open],
          ]} />
        </section>
        <section className="event-panel" aria-labelledby="passes-heading">
          <h2 id="passes-heading">Attendance</h2>
          <div className="headline-metric">
            <strong>{numberFormat.format(attendance.issued)}</strong>
            <span>passes issued</span>
          </div>
          <ValuesList items={[
            ["Paid", numberFormat.format(attendance.paid)],
            ["Free students", numberFormat.format(attendance.students)],
            ["Other complimentary", numberFormat.format(attendance.complimentary)],
            ["Paid tickets to reach minimum", showValue(attendance.remaining_paid)],
          ]} />
        </section>
        <section className="event-panel summary-budget" aria-labelledby="budget-summary">
          <h2 id="budget-summary">Cash budget</h2>
          <BudgetTotals budget={budget} />
        </section>
      </div>
      <div className="overview-grid">
        <AttendanceTargets data={data} edit={edit} />
        <NotesPanel area="meeting" title="Weekly organizer meeting" records={data.records.meeting} edit={edit} />
      </div>
      <NotesPanel area="assumptions" title="Notes & assumptions" records={data.records.assumptions} edit={edit} />
    </>
  );
}

export function TicketGuidance({ data, edit }: { data: EventData; edit: EditRecord }) {
  return (
    <div className="overview-grid">
      <AttendanceTargets data={data} edit={edit} />
      <NotesPanel area="ticket_notes" title="Ticket planning notes" records={data.records.ticket_notes} edit={edit} />
    </div>
  );
}

const filterKeys = ["week", "workstream", "status", "priority", "owner_ids"] as const;
type FilterKey = typeof filterKeys[number];
type DueMode = "" | "overdue" | "unscheduled" | "on";
type Filters = Partial<Record<FilterKey, string>>;
const unset = "__unset__";

function localDateKey() {
  const today = new Date();
  const part = (value: number) => String(value).padStart(2, "0");
  return `${today.getFullYear()}-${part(today.getMonth() + 1)}-${part(today.getDate())}`;
}

export function TaskView({ data, area, edit, remove, toggle, busy }: {
  data: EventData; area: "weekly" | "post"; edit: EditRecord;
  remove: (record: EventRecord, opener: HTMLButtonElement) => void;
  toggle: (record: EventRecord) => void; busy: boolean;
}) {
  const [filters, setFilters] = useState<Filters>({});
  const [dueMode, setDueMode] = useState<DueMode>("");
  const [dueDate, setDueDate] = useState("");
  const tracks = data.records[area].filter((record) => record.kind === "record");
  const fields = data.fields[area];
  const today = localDateKey();
  const active = Boolean(Object.values(filters).some(Boolean) || dueMode);
  const matches = tracks.filter(({ data: task }) => {
    const matchesFields = filterKeys.every((key) => {
      const expected = filters[key];
      const value = task[key];
      if (!expected) return true;
      if (Array.isArray(value)) return expected === unset ? value.length === 0 : value.includes(Number(expected));
      return expected === unset ? value == null : value === expected;
    });
    if (!matchesFields) return false;
    if (dueMode === "on") return !dueDate || task.due === dueDate;
    if (dueMode === "unscheduled") return task.due == null;
    if (dueMode === "overdue") {
      return typeof task.due === "string" && task.due < today && task.status !== "Done" && task.status !== "Cancelled";
    }
    return true;
  });
  const matchingIds = new Set(matches.map(({ id }) => id));
  const matchingWeeks = new Set(matches.map(({ data }) => data.week));
  const visible = data.records[area].filter(({ id, kind, data }) => (
    kind === "record" ? matchingIds.has(id) : !active || matchingWeeks.has(data.week)
  ));

  return (
    <>
      <form className="task-filters" aria-label="Filter tasks" onSubmit={(event) => event.preventDefault()}>
        {filterKeys.map((key) => {
          const field = fields.find((field) => field.key === key)!;
          const values = tracks.flatMap(({ data: task }) => {
            const value = task[key];
            return typeof value === "string" ? [value] : [];
          });
          const selected = filters[key];
          if (selected && selected !== unset) values.push(selected);
          const choices = field.choices.length ? field.choices : [...new Set(values)].sort();
          const options = key === "owner_ids"
            ? data.owners.map(({ id, name }) => [String(id), name])
            : choices.map((choice) => [choice, choice]);
          const label = key === "owner_ids" ? "Owner" : field.label;
          return (
            <label key={key}>
              {label}
              <select value={filters[key] ?? ""} onChange={(event) => setFilters({ ...filters, [key]: event.target.value })}>
                <option value="">All</option>
                <option value={unset}>{key === "owner_ids" ? "Unassigned" : "Unset"}</option>
                {options.map(([value, name]) => <option value={value} key={value}>{name}</option>)}
              </select>
            </label>
          );
        })}
        <label>
          Due date
          <select value={dueMode} onChange={(event) => setDueMode(event.target.value as DueMode)}>
            <option value="">Any date</option>
            <option value="overdue">Overdue</option>
            <option value="unscheduled">No due date</option>
            <option value="on">On a date</option>
          </select>
        </label>
        {dueMode === "on" && (
          <label>
            Choose date
            <input type="date" value={dueDate} onChange={(event) => setDueDate(event.target.value)} />
          </label>
        )}
        {active && <button className="event-button secondary clear-filters" type="button" onClick={() => {
          setFilters({});
          setDueMode("");
          setDueDate("");
        }}>Clear filters</button>}
      </form>
      <p className="result-count" role="status">{matches.length} of {tracks.length} tasks</p>
      <RecordList records={visible} fields={fields} area={area} owners={data.owners}
        edit={edit} remove={remove} toggle={toggle} busy={busy} empty={active ? "No tasks match these filters." : "No tasks yet."} />
    </>
  );
}

const previewFields: Partial<Record<Area, string[]>> = {
  weekly: ["week", "workstream", "due", "priority", "status", "owner_ids"],
  post: ["week", "workstream", "due", "priority", "status", "owner_ids"],
  tickets: ["date"],
  budget: ["type", "category", "status"],
  sponsors: ["stage", "proposal", "follow_up"],
  speakers: ["source", "announced", "participation", "due"],
  decisions: ["status", "due", "recommended"],
};

export function RecordList({ records, fields, area, owners, edit, remove, toggle, busy, empty }: {
  records: EventRecord[]; fields: Field[]; area: Area; owners: Owner[]; edit: EditRecord;
  remove: (record: EventRecord, opener: HTMLButtonElement) => void;
  toggle?: (record: EventRecord) => void; busy: boolean; empty?: string;
}) {
  if (!records.length) return <p className="event-empty">{empty ?? "No records yet."}</p>;
  const preview = previewFields[area] ?? [];
  const headlineKeys = area === "tickets"
    ? ["paid", "target", "students", "complimentary"]
    : area === "budget" ? ["planned", "actual"] : [];
  return (
    <ul className="record-list">
      {records.map((record) => {
        const { data } = record;
        const title = String(data.title);
        if (record.kind === "context") {
          return <li className="week-heading" key={record.id}><h2>{title}</h2></li>;
        }
        const complete = data.status === "Done";
        const detailFields = fields.filter(({ key }) => !["title", ...preview, ...headlineKeys].includes(key));
        const values = headlineKeys.map((key): [string, ReactNode] => {
          const field = fields.find((field) => field.key === key)!;
          return [field.label, showValue(data[key], field, owners)];
        });
        if (record.computed) {
          values.push(["Total issued", showValue(record.computed.issued)], [
            "Paid gap vs target",
            record.computed.paid_gap != null && record.computed.paid_gap > 0
              ? `+${showValue(record.computed.paid_gap)}` : showValue(record.computed.paid_gap),
          ]);
        }

        return (
          <li className="event-record" key={record.id}>
            <div className="record-heading">
              <div className="record-main">
                {toggle && (
                  <button type="button" className={`event-icon task-toggle${complete ? " complete" : ""}`}
                    aria-label={`${complete ? "Reopen" : "Complete"} ${title}`}
                    aria-disabled={busy} onClick={() => toggle(record)}>
                    {complete ? <RotateCcw size={17} aria-hidden="true" /> : <Check size={18} aria-hidden="true" />}
                  </button>
                )}
                <div>
                  <h2>{title}</h2>
                  <ul className="record-meta">
                    {preview.map((key) => {
                      const field = fields.find((field) => field.key === key)!;
                      const value = showValue(data[key], field, owners);
                      return value === "—" ? null : (
                        <li key={key} className={key === "status" || key === "priority" || key === "stage" ? "tag" : undefined}>
                          <span className="sr-only">{field.label} </span>{value}
                        </li>
                      );
                    })}
                  </ul>
                </div>
              </div>
              <div className="record-actions">
                <EditButton label={title} onClick={(event) => edit({ area, record }, event.currentTarget)} />
                <button type="button" className="event-icon danger" aria-label={`Delete ${title}`}
                  onClick={(event) => remove(record, event.currentTarget)}>
                  <Trash2 size={17} aria-hidden="true" />
                </button>
              </div>
            </div>
            {!!values.length && <ValuesList className="record-values" items={values} />}
            {!!detailFields.length && (
              <details className="record-details">
                <summary>Details<span className="sr-only"> for {title}</span></summary>
                <ValuesList items={detailFields.map((field) => [field.label, showValue(data[field.key], field, owners)])} />
              </details>
            )}
          </li>
        );
      })}
    </ul>
  );
}
