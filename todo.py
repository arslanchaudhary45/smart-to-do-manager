#!/usr/bin/env python3
"""Smart To-Do Manager — task manager with priorities, deadlines,
reminders and completion tracking.

Architecture
------------
This module is the **service layer**: pure functions that own the data
and the rules (``load_tasks`` / ``save_tasks`` plus ``add_task``,
``complete_task``, ``delete_task``, ``update_task``, ``list_tasks`` and
``overdue_tasks``). They raise :class:`TaskError` on bad input or a
missing task instead of printing or exiting, so the command-line app
and the Flask web app (``app.py``) can both use them.

The ``cmd_*`` functions at the bottom are the thin command-line
wrappers: they turn parsed arguments into service calls and print the
results. ``app.py`` does the same for HTTP requests.

Tasks are stored in ``tasks.json`` next to this file. Standard library
only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tasks.json")

PRIORITIES = ("low", "medium", "high")
PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


class TaskError(ValueError):
    """Raised when a task operation is invalid (bad input, missing task)."""


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def load_tasks() -> list[dict]:
    """Load all tasks from :data:`DATA_FILE`.

    Returns an empty list when the file does not exist yet, and also
    when it is corrupted (a warning is printed to stderr in that case).
    """
    if not os.path.exists(DATA_FILE):
        return []
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError:
            print(f"Warning: {DATA_FILE} is corrupted; starting with an "
                  "empty list.", file=sys.stderr)
            return []
    return data if isinstance(data, list) else []


def save_tasks(tasks: list[dict]) -> None:
    """Persist ``tasks`` to :data:`DATA_FILE` as indented JSON."""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(tasks, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Pure helpers (no I/O)
# ---------------------------------------------------------------------------

def parse_date(value: str, name: str = "date") -> date:
    """Parse a ``YYYY-MM-DD`` string into a :class:`datetime.date`.

    Raises :class:`TaskError` on bad input. (``argparse`` treats a
    ``ValueError`` from a ``type=`` callable as an invalid value, so
    this doubles as the CLI date parser.)
    """
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise TaskError(f"invalid {name} {value!r}: expected YYYY-MM-DD")


def next_id(tasks: list[dict]) -> int:
    """Return the next free task id for ``tasks``."""
    return max((t["id"] for t in tasks), default=0) + 1


def find_task(tasks: list[dict], task_id: int) -> dict | None:
    """Return the task with ``task_id``, or ``None`` when it is missing."""
    for task in tasks:
        if task["id"] == task_id:
            return task
    return None


def task_status(task: dict, today: date) -> tuple[str, str]:
    """Return ``(label, badge)`` describing a task's state on ``today``.

    Labels are ``"Done"``, ``"Overdue"``, ``"Reminder due"`` or
    ``"Pending"``; badges are the matching CSS badge classes
    (``green`` / ``red`` / ``amber`` / ``gray``).
    """
    if task["done"]:
        return "Done", "green"
    if task.get("due") and parse_date(task["due"]) < today:
        return "Overdue", "red"
    if task.get("reminder") and parse_date(task["reminder"]) <= today:
        return "Reminder due", "amber"
    return "Pending", "gray"


def format_task(task: dict) -> str:
    """Render one task as a multi-line string for the command line."""
    status = "✓ done" if task["done"] else "○ pending"
    due = task.get("due") or "-"
    reminder = task.get("reminder") or "-"
    created = task.get("created") or "-"
    completed = task.get("completed_at") or "-"
    return (
        f"[{task['id']}] {task['title']}\n"
        f"    priority: {task['priority']} | due: {due} | reminder: {reminder}\n"
        f"    status: {status} | created: {created} | completed: {completed}"
    )


# ---------------------------------------------------------------------------
# Service operations (load, validate, mutate, save, return the result)
# ---------------------------------------------------------------------------

def add_task(title: str, priority: str = "medium",
             due: date | None = None,
             reminder: date | None = None) -> dict:
    """Create a task, persist it and return it.

    Raises :class:`TaskError` when the title is blank or the priority
    is not one of ``low`` / ``medium`` / ``high``.
    """
    title = title.strip()
    if not title:
        raise TaskError("Title is required.")
    if priority not in PRIORITIES:
        raise TaskError(f"Invalid priority {priority!r}: "
                        f"expected one of {', '.join(PRIORITIES)}.")
    tasks = load_tasks()
    task = {
        "id": next_id(tasks),
        "title": title,
        "priority": priority,
        "due": due.isoformat() if due else None,
        "reminder": reminder.isoformat() if reminder else None,
        "done": False,
        "created": date.today().isoformat(),
        "completed_at": None,
    }
    tasks.append(task)
    save_tasks(tasks)
    return task


def list_tasks(status: str = "all", sort: str = "due") -> list[dict]:
    """Return tasks filtered by ``status`` and sorted by ``sort``.

    ``status`` is ``"all"`` / ``"pending"`` / ``"done"``; ``sort`` is
    ``"due"`` (due date, then priority) or ``"priority"`` (high to low,
    then due date). Raises :class:`TaskError` on an unknown value.
    """
    if status not in ("all", "pending", "done"):
        raise TaskError(f"Invalid status {status!r}: "
                        "expected all, pending or done.")
    if sort not in ("due", "priority"):
        raise TaskError(f"Invalid sort {sort!r}: expected due or priority.")
    tasks = load_tasks()
    if status == "pending":
        tasks = [t for t in tasks if not t["done"]]
    elif status == "done":
        tasks = [t for t in tasks if t["done"]]
    if sort == "priority":
        tasks.sort(key=lambda t: (PRIORITY_RANK[t["priority"]],
                                  t.get("due") or "9999-12-31"))
    else:
        tasks.sort(key=lambda t: (t.get("due") is None, t.get("due") or "",
                                  PRIORITY_RANK[t["priority"]]))
    return tasks


def task_stats(today: date | None = None) -> dict[str, int]:
    """Return ``{"total", "pending", "done", "overdue"}`` counts."""
    today = today or date.today()
    tasks = load_tasks()
    return {
        "total": len(tasks),
        "pending": sum(1 for t in tasks if not t["done"]),
        "done": sum(1 for t in tasks if t["done"]),
        "overdue": sum(1 for t in tasks
                       if not t["done"] and t.get("due")
                       and parse_date(t["due"]) < today),
    }


def overdue_tasks(today: date | None = None) -> list[dict]:
    """Return pending tasks whose due date is before ``today``.

    Raises :class:`TaskError` when a stored due date is malformed.
    """
    today = today or date.today()
    return sorted(
        (t for t in load_tasks()
         if not t["done"] and t.get("due") and parse_date(t["due"]) < today),
        key=lambda t: t["due"],
    )


def complete_task(task_id: int) -> dict:
    """Mark a task done (stamping today's date) and return it.

    Raises :class:`TaskError` when the task is missing or already done.
    """
    tasks = load_tasks()
    task = find_task(tasks, task_id)
    if task is None:
        raise TaskError(f"No task with id {task_id}.")
    if task["done"]:
        raise TaskError(f"Task [{task_id}] is already completed.")
    task["done"] = True
    task["completed_at"] = date.today().isoformat()
    save_tasks(tasks)
    return task


def delete_task(task_id: int) -> dict:
    """Delete a task and return it.

    Raises :class:`TaskError` when the task is missing.
    """
    tasks = load_tasks()
    task = find_task(tasks, task_id)
    if task is None:
        raise TaskError(f"No task with id {task_id}.")
    tasks.remove(task)
    save_tasks(tasks)
    return task


def update_task(task_id: int, title: str | None = None,
                priority: str | None = None,
                due: date | None = None, clear_due: bool = False,
                reminder: date | None = None,
                clear_reminder: bool = False) -> tuple[dict, list[str]]:
    """Update a task's fields and return ``(task, changed)``.

    Only the arguments that are not ``None`` (or the ``clear_*`` flags)
    change anything; ``changed`` lists what was updated. Raises
    :class:`TaskError` when the task is missing, nothing changes, or a
    value is invalid.
    """
    tasks = load_tasks()
    task = find_task(tasks, task_id)
    if task is None:
        raise TaskError(f"No task with id {task_id}.")
    changed: list[str] = []
    if title is not None:
        title = title.strip()
        if not title:
            raise TaskError("Title is required.")
        task["title"] = title
        changed.append("title")
    if priority is not None:
        if priority not in PRIORITIES:
            raise TaskError(f"Invalid priority {priority!r}: "
                            f"expected one of {', '.join(PRIORITIES)}.")
        task["priority"] = priority
        changed.append("priority")
    if due is not None:
        task["due"] = due.isoformat()
        changed.append("due date")
    if clear_due:
        task["due"] = None
        changed.append("due date cleared")
    if reminder is not None:
        task["reminder"] = reminder.isoformat()
        changed.append("reminder")
    if clear_reminder:
        task["reminder"] = None
        changed.append("reminder cleared")
    if not changed:
        raise TaskError("Nothing to change — pass --title, --priority, "
                        "--due, --reminder, --clear-due or --clear-reminder.")
    save_tasks(tasks)
    return task, changed


# ---------------------------------------------------------------------------
# Command-line wrappers (thin: arguments -> service -> printed output)
# ---------------------------------------------------------------------------

def cmd_add(args: argparse.Namespace) -> int:
    """Add a task from parsed CLI arguments."""
    try:
        task = add_task(args.title, args.priority, args.due, args.reminder)
    except TaskError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Added task [{task['id']}] {task['title']!r} "
          f"(priority: {task['priority']}, due: {task['due'] or '-'})")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """List tasks from parsed CLI arguments."""
    try:
        tasks = list_tasks(args.status, args.sort)
    except TaskError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if not tasks:
        print("No tasks found.")
        return 0
    today = date.today()
    for task in tasks:
        print(format_task(task))
        # Reminder / overdue hints on the list itself.
        if not task["done"]:
            if task.get("due") and parse_date(task["due"]) < today:
                print("    ⚠ OVERDUE")
            elif task.get("reminder") and parse_date(task["reminder"]) <= today:
                print("    ⏰ Reminder due!")
    return 0


def cmd_complete(args: argparse.Namespace) -> int:
    """Mark a task as done from parsed CLI arguments."""
    try:
        task = complete_task(args.id)
    except TaskError as exc:
        message = str(exc)
        if "already completed" in message:
            print(message)
            return 0
        print(f"Error: {message}", file=sys.stderr)
        return 1
    print(f"Completed task [{task['id']}] {task['title']!r}.")
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    """Delete a task from parsed CLI arguments."""
    try:
        task = delete_task(args.id)
    except TaskError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Deleted task [{task['id']}] {task['title']!r}.")
    return 0


def cmd_overdue(args: argparse.Namespace) -> int:
    """Show overdue pending tasks from parsed CLI arguments."""
    try:
        overdue = overdue_tasks()
    except TaskError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if not overdue:
        print("No overdue tasks. 🎉")
        return 0
    today = date.today()
    print(f"{len(overdue)} overdue task(s):")
    for task in overdue:
        days = (today - parse_date(task["due"])).days
        print(format_task(task))
        print(f"    ⚠ {days} day(s) overdue")
    return 0


def cmd_edit(args: argparse.Namespace) -> int:
    """Edit a task from parsed CLI arguments."""
    try:
        task, changed = update_task(args.id, title=args.title,
                                    priority=args.priority, due=args.due,
                                    clear_due=args.clear_due,
                                    reminder=args.reminder,
                                    clear_reminder=args.clear_reminder)
    except TaskError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Updated task [{task['id']}]: {', '.join(changed)}.")
    print(format_task(task))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="todo.py",
        description="Smart To-Do Manager — tasks with priorities, deadlines, "
                    "reminders and completion tracking.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="Add a new task.")
    p_add.add_argument("title", help="Task title.")
    p_add.add_argument("--priority", choices=PRIORITIES, default="medium",
                       help="Priority: low, medium or high (default: medium).")
    p_add.add_argument("--due", type=parse_date, default=None,
                       help="Due date as YYYY-MM-DD.")
    p_add.add_argument("--reminder", type=parse_date, default=None,
                       help="Reminder date as YYYY-MM-DD.")
    p_add.set_defaults(func=cmd_add)

    p_list = sub.add_parser("list", help="List tasks.")
    p_list.add_argument("--status", choices=("all", "pending", "done"),
                        default="all", help="Filter by status (default: all).")
    p_list.add_argument("--sort", choices=("priority", "due"), default="due",
                        help="Sort by priority or due date (default: due).")
    p_list.set_defaults(func=cmd_list)

    p_complete = sub.add_parser("complete", help="Mark a task as done.")
    p_complete.add_argument("id", type=int, help="Task id.")
    p_complete.set_defaults(func=cmd_complete)

    p_delete = sub.add_parser("delete", help="Delete a task.")
    p_delete.add_argument("id", type=int, help="Task id.")
    p_delete.set_defaults(func=cmd_delete)

    p_overdue = sub.add_parser("overdue", help="Show overdue pending tasks.")
    p_overdue.set_defaults(func=cmd_overdue)

    p_edit = sub.add_parser("edit", help="Edit a task.")
    p_edit.add_argument("id", type=int, help="Task id.")
    p_edit.add_argument("--title", help="New title.")
    p_edit.add_argument("--priority", choices=PRIORITIES, help="New priority.")
    p_edit.add_argument("--due", type=parse_date, help="New due date (YYYY-MM-DD).")
    p_edit.add_argument("--reminder", type=parse_date,
                        help="New reminder date (YYYY-MM-DD).")
    p_edit.add_argument("--clear-due", action="store_true",
                        help="Remove the due date.")
    p_edit.add_argument("--clear-reminder", action="store_true",
                        help="Remove the reminder.")
    p_edit.set_defaults(func=cmd_edit)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the command-line app."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
