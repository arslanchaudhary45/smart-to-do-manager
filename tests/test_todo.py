"""Unit tests for the Smart To-Do Manager service layer (todo.py).

Run from the project folder with:

    pip install -r requirements-dev.txt
    pytest

Tests use a temporary data file (``todo.DATA_FILE`` is pointed at
``tmp_path``), so they never touch the real ``tasks.json``.
"""

from __future__ import annotations

import json
from datetime import date

import pytest

import todo


@pytest.fixture(autouse=True)
def isolated_data_file(tmp_path, monkeypatch):
    """Point the service at a fresh temporary data file per test."""
    monkeypatch.setattr(todo, "DATA_FILE", str(tmp_path / "tasks.json"))


def test_add_task_defaults():
    """A new task gets an id, medium priority and no dates by default."""
    task = todo.add_task("Buy groceries")
    assert task["id"] == 1
    assert task["title"] == "Buy groceries"
    assert task["priority"] == "medium"
    assert task["due"] is None
    assert task["reminder"] is None
    assert task["done"] is False
    assert task["created"] == date.today().isoformat()
    assert task["completed_at"] is None


def test_add_task_strips_title_and_stores_dates():
    """Titles are stripped; given dates are stored as ISO strings."""
    task = todo.add_task("  Read a book  ", priority="high",
                         due=date(2026, 12, 1),
                         reminder=date(2026, 11, 30))
    assert task["title"] == "Read a book"
    assert task["due"] == "2026-12-01"
    assert task["reminder"] == "2026-11-30"


def test_add_task_rejects_blank_title():
    """Blank titles are refused with a clear error."""
    with pytest.raises(todo.TaskError, match="Title is required"):
        todo.add_task("   ")


def test_add_task_rejects_bad_priority():
    """Anything outside low/medium/high is refused."""
    with pytest.raises(todo.TaskError, match="Invalid priority"):
        todo.add_task("Test", priority="urgent")


def test_ids_increment():
    """Ids keep increasing across adds."""
    first = todo.add_task("One")
    second = todo.add_task("Two")
    assert (first["id"], second["id"]) == (1, 2)


def test_list_tasks_filters_and_sorts():
    """Status filters and both sort orders work."""
    todo.add_task("Late", due=date(2026, 11, 1))
    todo.add_task("Soon", priority="high", due=date(2026, 12, 1))
    todo.add_task("Done one")
    todo.complete_task(3)

    assert [t["id"] for t in todo.list_tasks("pending", "due")] == [1, 2]
    assert [t["id"] for t in todo.list_tasks("done")] == [3]
    # Priority sort puts the high-priority task first.
    assert todo.list_tasks("all", "priority")[0]["id"] == 2


def test_list_tasks_rejects_bad_arguments():
    """Unknown status/sort values raise instead of silently misbehaving."""
    with pytest.raises(todo.TaskError, match="Invalid status"):
        todo.list_tasks(status="weird")
    with pytest.raises(todo.TaskError, match="Invalid sort"):
        todo.list_tasks(sort="weird")


def test_task_stats_counts():
    """Stats count total, pending, done and overdue tasks."""
    todo.add_task("Overdue", due=date(2026, 1, 1))
    todo.add_task("Future", due=date(2027, 1, 1))
    todo.add_task("Finished")
    todo.complete_task(3)
    stats = todo.task_stats(today=date(2026, 11, 27))
    assert stats == {"total": 3, "pending": 2, "done": 1, "overdue": 1}


def test_overdue_tasks_only_pending_and_past_due():
    """Overdue means pending with a due date before today."""
    todo.add_task("Old", due=date(2026, 1, 1))
    todo.add_task("New", due=date(2027, 1, 1))
    todo.add_task("Old but done", due=date(2026, 1, 1))
    todo.complete_task(3)
    assert [t["id"] for t in todo.overdue_tasks(date(2026, 11, 27))] == [1]


def test_task_status_labels():
    """Status labels and badges cover done, overdue, reminder, pending."""
    today = date(2026, 11, 27)
    assert todo.task_status({"done": True}, today) == ("Done", "green")
    assert todo.task_status(
        {"done": False, "due": "2026-11-01"}, today) == ("Overdue", "red")
    assert todo.task_status(
        {"done": False, "due": "2026-12-01", "reminder": "2026-11-27"},
        today) == ("Reminder due", "amber")
    assert todo.task_status(
        {"done": False, "due": "2026-12-01"}, today) == ("Pending", "gray")


def test_complete_task_marks_done_and_stamps_date():
    """Completing sets done and today's completion date."""
    todo.add_task("Do it")
    task = todo.complete_task(1)
    assert task["done"] is True
    assert task["completed_at"] == date.today().isoformat()


def test_complete_task_missing_or_already_done_raises():
    """Completing a missing or already-done task is an error."""
    with pytest.raises(todo.TaskError, match="No task with id 9"):
        todo.complete_task(9)
    todo.add_task("Do it")
    todo.complete_task(1)
    with pytest.raises(todo.TaskError, match="already completed"):
        todo.complete_task(1)


def test_delete_task_removes_and_missing_raises():
    """Deleting removes the task; a missing id is an error."""
    todo.add_task("Gone")
    deleted = todo.delete_task(1)
    assert deleted["title"] == "Gone"
    assert todo.load_tasks() == []
    with pytest.raises(todo.TaskError, match="No task with id 1"):
        todo.delete_task(1)


def test_update_task_changes_only_given_fields():
    """Updating changes the given fields and reports what changed."""
    todo.add_task("Old", priority="low")
    task, changed = todo.update_task(1, title="New", priority="high")
    assert task["title"] == "New"
    assert task["priority"] == "high"
    assert changed == ["title", "priority"]


def test_update_task_clears_dates():
    """The clear flags remove due and reminder dates."""
    todo.add_task("Dated", due=date(2026, 12, 1),
                  reminder=date(2026, 11, 30))
    task, changed = todo.update_task(1, clear_due=True, clear_reminder=True)
    assert task["due"] is None
    assert task["reminder"] is None
    assert "due date cleared" in changed


def test_update_task_nothing_to_change_raises():
    """Updating with no fields is an error, not a silent no-op."""
    todo.add_task("Same")
    with pytest.raises(todo.TaskError, match="Nothing to change"):
        todo.update_task(1)


def test_update_task_missing_raises():
    """Updating a missing task is an error."""
    with pytest.raises(todo.TaskError, match="No task with id 7"):
        todo.update_task(7, title="Nope")


def test_parse_date_valid_and_invalid():
    """Valid dates parse; anything else raises TaskError."""
    assert todo.parse_date("2026-11-27") == date(2026, 11, 27)
    with pytest.raises(todo.TaskError, match="expected YYYY-MM-DD"):
        todo.parse_date("27/11/2026")
    with pytest.raises(todo.TaskError, match="expected YYYY-MM-DD"):
        todo.parse_date("2026-13-01")


def test_load_tasks_survives_corrupted_file(tmp_path, monkeypatch):
    """A corrupted tasks.json starts empty instead of crashing."""
    bad_file = tmp_path / "tasks.json"
    bad_file.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(todo, "DATA_FILE", str(bad_file))
    assert todo.load_tasks() == []


def test_save_and_load_round_trip():
    """Saved tasks load back exactly."""
    todo.add_task("Round trip", priority="low")
    stored = json.loads(open(todo.DATA_FILE, encoding="utf-8").read())
    assert stored[0]["title"] == "Round trip"
    assert todo.load_tasks()[0]["title"] == "Round trip"
