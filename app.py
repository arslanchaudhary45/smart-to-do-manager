#!/usr/bin/env python3
"""Smart To-Do Manager — web UI (Flask).

Thin routes only: each handler parses and validates its HTTP input,
calls one service function from :mod:`todo`, then renders a page or
redirects. All rules (validation, ids, sorting, statuses) live in
``todo.py``; nothing about tasks is decided here.

Run it with:

    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Set the PORT environment variable to use a different port.
The command-line app still works exactly as before: python3 todo.py --help
"""

import os
import sys
from datetime import date, datetime

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import todo

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-key")

APP_NAME = "Smart To-Do Manager"
APP_TAGLINE = "Tasks with priorities, deadlines, reminders and completion tracking"

# Badge class per priority (presentation only; the rule lives in todo.py).
PRIORITY_BADGE = {"high": "red", "medium": "amber", "low": "indigo"}


def parse_date_field(value: str | None) -> date | None:
    """Parse a ``YYYY-MM-DD`` form value; ``None`` when blank.

    Raises :class:`todo.TaskError` on a malformed date.
    """
    value = (value or "").strip()
    if not value:
        return None
    return todo.parse_date(value)


def with_status(task: dict, today: date) -> dict:
    """Return a copy of ``task`` decorated with status/priority badges."""
    label, badge = todo.task_status(task, today)
    return {**task, "status_label": label, "status_badge": badge,
            "priority_badge": PRIORITY_BADGE.get(task["priority"], "gray")}


@app.context_processor
def inject_globals() -> dict:
    """Make the app name and tagline available to every template."""
    return {"app_name": APP_NAME, "app_tagline": APP_TAGLINE}


@app.route("/")
def index() -> str:
    """Dashboard: stat cards, add-task form and the task table."""
    status = request.args.get("status", "all")
    sort = request.args.get("sort", "due")
    try:
        tasks = todo.list_tasks(status, sort)
        stats = todo.task_stats()
    except todo.TaskError as exc:
        flash(str(exc), "error")
        tasks, stats = [], {"total": 0, "pending": 0, "done": 0, "overdue": 0}
    today = date.today()
    rows = [with_status(t, today) for t in tasks]
    return render_template("index.html", tasks=rows, stats=stats,
                           status=status, sort=sort,
                           priorities=todo.PRIORITIES)


@app.route("/add", methods=["POST"])
def add() -> str:
    """Add a task from the dashboard form, then go back to the list."""
    try:
        due = parse_date_field(request.form.get("due"))
        reminder = parse_date_field(request.form.get("reminder"))
        task = todo.add_task(request.form.get("title", ""),
                             request.form.get("priority", "medium"),
                             due, reminder)
    except todo.TaskError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(f"Added task [{task['id']}] {task['title']!r}.", "success")
    return redirect(url_for("index"))


@app.route("/complete/<int:task_id>", methods=["POST"])
def complete(task_id: int) -> str:
    """Mark a task done, then go back to the list."""
    try:
        task = todo.complete_task(task_id)
    except todo.TaskError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(f"Completed task [{task['id']}] {task['title']!r}.", "success")
    return redirect(url_for("index"))


@app.route("/delete/<int:task_id>", methods=["POST"])
def delete(task_id: int) -> str:
    """Delete a task, then go back to the list."""
    try:
        task = todo.delete_task(task_id)
    except todo.TaskError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(f"Deleted task [{task['id']}] {task['title']!r}.", "success")
    return redirect(url_for("index"))


@app.route("/edit/<int:task_id>")
def edit_form(task_id: int) -> str:
    """Show the edit form for one task."""
    task = todo.find_task(todo.load_tasks(), task_id)
    if task is None:
        flash(f"No task with id {task_id}.", "error")
        return redirect(url_for("index"))
    return render_template("edit.html", task=task,
                           priorities=todo.PRIORITIES)


@app.route("/edit/<int:task_id>", methods=["POST"])
def edit(task_id: int) -> str:
    """Save an edited task, then go back to the list.

    Only fields that actually differ from the stored task are passed
    to the service, so the confirmation names exactly what changed.
    An emptied date field clears that date.
    """
    current = todo.find_task(todo.load_tasks(), task_id)
    if current is None:
        flash(f"No task with id {task_id}.", "error")
        return redirect(url_for("index"))
    try:
        due = parse_date_field(request.form.get("due"))
        reminder = parse_date_field(request.form.get("reminder"))
        title = request.form.get("title", "").strip()
        priority = request.form.get("priority")
        task, changed = todo.update_task(
            task_id,
            title=None if title == current.get("title") else title,
            priority=None if priority == current.get("priority") else priority,
            due=due,
            clear_due=due is None and bool(current.get("due")),
            reminder=reminder,
            clear_reminder=reminder is None and bool(current.get("reminder")))
    except todo.TaskError as exc:
        flash(str(exc), "error")
        return redirect(url_for("edit_form", task_id=task_id))
    flash(f"Updated task [{task['id']}]: {', '.join(changed)}.", "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port)
