import {
  CalendarDays, ClipboardCheck, LayoutDashboard, ListChecks, Mic2, Ticket, UsersRound, Wallet,
} from "lucide-react";

export const sections = {
  overview: { label: "Overview", icon: LayoutDashboard },
  weekly: { label: "Weekly Agenda", icon: CalendarDays },
  tickets: { label: "Ticket KPIs", icon: Ticket },
  budget: { label: "Budget", icon: Wallet },
  sponsors: { label: "Sponsors", icon: UsersRound },
  speakers: { label: "Speaker Tracker", icon: Mic2 },
  decisions: { label: "Critical Decisions", icon: ClipboardCheck },
  post: { label: "Post Event", icon: ListChecks },
};

export type Section = keyof typeof sections;

export const recordNames = {
  weekly: "task",
  post: "task",
  tickets: "checkpoint",
  budget: "budget line",
  sponsors: "lead",
  speakers: "program entry",
  decisions: "decision",
  targets: "attendance targets",
  meeting: "agenda item",
  assumptions: "note",
  ticket_notes: "ticket planning note",
};

export type Area = keyof typeof recordNames;
export type Value = string | number | number[] | null;
export type Values = Record<string, Value>;
export type Field = {
  key: string;
  label: string;
  kind: "text" | "long" | "date" | "choice" | "count" | "money" | "owners";
  choices: string[];
  required: boolean;
};
export type Owner = { id: number; name: string };
export type EventRecord = {
  id: number;
  kind: "record" | "context";
  data: Values;
  computed?: { issued: number | null; paid_gap: number | null };
};
export type Summary = {
  tasks: { total: number; done: number; blocked: number; critical_open: number; completion_percent: number };
  attendance: { paid: number; students: number; complimentary: number; issued: number; remaining_paid: number | null };
  budget: {
    planned_income: string; planned_expense: string; planned_net: string;
    actual_income: string; actual_expense: string; actual_net: string;
  };
};
export type Snapshot = { records: Record<Area, EventRecord[]>; owners: Owner[]; summary: Summary };
export type EventData = Snapshot & { fields: Record<Area, Field[]> };
export type EditorState = { area: Area; record?: EventRecord };
export type EditRecord = (editor: EditorState, opener: HTMLButtonElement) => void;

export const numberFormat = new Intl.NumberFormat("en", { maximumFractionDigits: 1 });
export const euro = new Intl.NumberFormat("en", { style: "currency", currency: "EUR" });
const dateFormat = new Intl.DateTimeFormat("en", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
});

export function showValue(value: Value | undefined, field?: Field, owners: Owner[] = []) {
  if (value == null) return "—";
  if (Array.isArray(value)) {
    return value.map((id) => owners.find((owner) => owner.id === id)?.name).filter(Boolean).join(", ") || "—";
  }
  if (field?.kind === "date") return dateFormat.format(new Date(`${value}T00:00:00Z`));
  if (field?.kind === "money") return euro.format(Number(value));
  return typeof value === "number" ? numberFormat.format(value) : value;
}

export function recordsPath(area: Area, id?: number) {
  return `/api/event/records/${area}${id === undefined ? "" : `/${id}`}`;
}

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, { ...options, cache: "no-store" });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Couldn’t save the change. Try again.");
  }
  return response.json();
}
