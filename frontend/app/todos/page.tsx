"use client";

import { AlertCircle, Check, ListChecks, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

type Todo = {
  id: number;
  title: string;
  completed: boolean;
};

const api = "/api/todos";
const titleLimit = 200;

async function request(path: string, options?: RequestInit) {
  const response = await fetch(path, { ...options, cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Todo API returned ${response.status}`);
  }
  return response;
}

export default function TodoPage() {
  const [todos, setTodos] = useState<Todo[]>([]);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [title, setTitle] = useState("");
  const [titleError, setTitleError] = useState("");
  const [actionError, setActionError] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const [pending, setPending] = useState<"add" | "update" | "delete" | null>(null);
  const titleInput = useRef<HTMLInputElement>(null);
  const completed = todos.filter((todo) => todo.completed).length;
  const ready = loadState === "ready";
  const busy = pending !== null;

  useEffect(() => {
    const controller = new AbortController();

    async function loadTodos() {
      try {
        const response = await request(api, { signal: controller.signal });
        const items: Todo[] = await response.json();
        if (controller.signal.aborted) return;
        setTodos(items);
        setLoadState("ready");
      } catch {
        if (!controller.signal.aborted) setLoadState("error");
      }
    }

    void loadTodos();
    return () => controller.abort();
  }, [loadAttempt]);

  function retryLoad() {
    titleInput.current?.focus();
    setLoadState("loading");
    setLoadAttempt((attempt) => attempt + 1);
  }

  async function addTodo(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || busy) return;
    const form = event.currentTarget;

    const trimmed = title.trim();
    if (trimmed.length === 0 || [...trimmed].length > titleLimit) {
      setTitleError(trimmed ? `Use ${titleLimit} characters or fewer.` : "Enter a todo title.");
      titleInput.current?.focus();
      return;
    }

    setTitleError("");
    setActionError("");
    setAnnouncement("Adding todo…");
    setPending("add");
    try {
      const response = await request(api, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: trimmed }),
      });
      const todo: Todo = await response.json();
      setTodos((items) => [...items, todo]);
      setTitle("");
      setAnnouncement(`Added ${todo.title}.`);
      if (form.contains(document.activeElement)) titleInput.current?.focus();
    } catch {
      setAnnouncement("");
      setActionError("Couldn’t add the todo. Try again.");
    } finally {
      setPending(null);
    }
  }

  async function updateTodo(todo: Todo, checked: boolean) {
    if (busy) return;
    setPending("update");
    setActionError("");
    setAnnouncement("Saving todo…");

    try {
      const response = await request(`${api}/${todo.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ completed: checked }),
      });
      const updated: Todo = await response.json();
      setTodos((items) => items.map((item) => item.id === updated.id ? updated : item));
      setAnnouncement(checked ? `Completed ${todo.title}.` : `Reopened ${todo.title}.`);
    } catch {
      setAnnouncement("");
      setActionError("Couldn’t save the change. Try again.");
    } finally {
      setPending(null);
    }
  }

  async function deleteTodo(todo: Todo, index: number) {
    if (busy) return;
    setPending("delete");
    setActionError("");
    setAnnouncement("Deleting todo…");

    try {
      await request(`${api}/${todo.id}`, { method: "DELETE" });
      if (document.activeElement?.id === `delete-${todo.id}`) {
        const neighbor = todos[index + 1] ?? todos[index - 1];
        const neighborButton = neighbor && document.getElementById(`delete-${neighbor.id}`);
        (neighborButton || titleInput.current)?.focus();
      }
      setTodos((items) => items.filter((item) => item.id !== todo.id));
      setAnnouncement(`Deleted ${todo.title}.`);
    } catch {
      setAnnouncement("");
      setActionError("Couldn’t delete the todo. Try again.");
    } finally {
      setPending(null);
    }
  }

  return (
    <>
      <header className="site-header">
        <div className="wordmark">
          <span className="brand-icon"><ListChecks size={21} aria-hidden="true" /></span>
          <Link className="brand-link" href="/">Daylist</Link>
        </div>
      </header>

      <main className="workspace">
        <h1>Your todos<span className="heading-period">.</span></h1>

        <form className="composer" onSubmit={addTodo}>
          <label htmlFor="todo-title">New todo</label>
          <div className="composer-row">
            <input
              id="todo-title"
              ref={titleInput}
              placeholder="What needs doing?"
              value={title}
              onChange={(event) => {
                setTitle(event.target.value);
                setTitleError("");
              }}
              dir="auto"
              autoComplete="off"
              readOnly={pending === "add"}
              aria-invalid={Boolean(titleError)}
              aria-describedby={titleError ? "title-error" : undefined}
            />
            <button type="submit" className="primary-button" aria-disabled={!ready || busy}>
              <Plus size={19} aria-hidden="true" />
              {pending === "add" ? "Adding…" : "Add todo"}
            </button>
          </div>
          {titleError && <p className="field-error" id="title-error" role="alert">{titleError}</p>}
        </form>

        {actionError && (
          <p className="action-error" role="alert">
            <AlertCircle size={18} aria-hidden="true" /> {actionError}
          </p>
        )}
        <p className="sr-only" role="status">{announcement}</p>

        <section className="todo-card" aria-labelledby="list-heading">
          <div className="list-heading">
            <h2 id="list-heading">Task list</h2>
            {ready && <p>{completed} of {todos.length} complete</p>}
          </div>

          {loadState === "loading" && (
            <div className="list-state" role="status">
              <span className="spinner" aria-hidden="true" />
              <p>Loading your todos…</p>
            </div>
          )}

          {loadState === "error" && (
            <div className="list-state">
              <span className="state-icon"><AlertCircle size={24} aria-hidden="true" /></span>
              <p className="state-title" role="alert">Couldn’t load your todos.</p>
              <button type="button" className="retry-button" onClick={retryLoad}>Try again</button>
            </div>
          )}

          {ready && todos.length === 0 && (
            <div className="list-state" role="status">
              <span className="state-icon"><ListChecks size={25} aria-hidden="true" /></span>
              <p className="state-title">No todos yet</p>
              <p>Add your first todo above.</p>
            </div>
          )}

          {ready && todos.length > 0 && (
            <ul className="todo-list">
              {todos.map((todo, index) => (
                <li key={todo.id} className="todo-row">
                  <label className="todo-label">
                    <span className="checkbox">
                      <input
                        type="checkbox"
                        checked={todo.completed}
                        aria-disabled={busy}
                        onChange={(event) => void updateTodo(todo, event.currentTarget.checked)}
                      />
                      <Check size={15} strokeWidth={2.8} aria-hidden="true" />
                    </span>
                    <span className={todo.completed ? "todo-title completed" : "todo-title"} dir="auto">
                      {todo.title}
                    </span>
                  </label>
                  <button
                    type="button"
                    id={`delete-${todo.id}`}
                    className="delete-button"
                    aria-label={`Delete ${todo.title}`}
                    aria-disabled={busy}
                    onClick={() => void deleteTodo(todo, index)}
                  >
                    <Trash2 size={18} aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </>
  );
}
