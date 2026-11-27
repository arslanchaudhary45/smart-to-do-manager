# Smart To-Do Manager

A task manager with priorities, deadlines, reminders, and completion
tracking. Tasks are stored in `tasks.json` next to the code. Use it from
the command line or from the web app below.

## Web app

```bash
cd smart-to-do-manager
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser. The web app has the same
features as the command line: add, list, filter, complete, edit and delete
tasks, with overdue and reminder badges. Set the `PORT` environment
variable to run on a different port.

## Setup

```bash
cd smart-to-do-manager
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Requirements

- Python 3.12+
- Flask (for the web app only; see `requirements.txt`)

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests in `tests/` cover the service layer in `todo.py`: adding,
completing, deleting and editing tasks, validation errors, overdue
detection, status labels and corrupted data files.

## Architecture

- `todo.py` — the service layer: task rules, validation and storage
  (typed functions, `TaskError` on bad input). The `cmd_*` functions
  at the bottom are thin command-line wrappers around it.
- `app.py` — the Flask web UI: thin routes that validate HTTP input
  and call the service. No task rules live in the routes.
- `templates/` + `static/` — the web pages and the shared design
  system (same layout, colors and components as the other projects).
- `tasks.json` — the data file (created on first use).

## Command line

```bash
cd smart-to-do-manager
python3 todo.py --help
```

## Commands

### Add a task

```bash
python3 todo.py add "Buy groceries" --priority high --due 2026-11-30 --reminder 2026-11-29
python3 todo.py add "Read a book"                      # defaults: priority medium, no due date
```

Options: `--priority low|medium|high` (default `medium`), `--due YYYY-MM-DD`,
`--reminder YYYY-MM-DD`.

### List tasks

```bash
python3 todo.py list                          # all tasks, sorted by due date
python3 todo.py list --status pending         # only pending tasks
python3 todo.py list --status done            # only completed tasks
python3 todo.py list --sort priority          # sort high → low priority
```

`list` also flags overdue tasks and reminders that are due.

### Complete a task

```bash
python3 todo.py complete 1
```

### Edit a task

```bash
python3 todo.py edit 1 --title "Buy milk" --priority low
python3 todo.py edit 1 --due 2026-12-05 --reminder 2026-12-04
python3 todo.py edit 1 --clear-due            # remove the due date
python3 todo.py edit 1 --clear-reminder       # remove the reminder
```

### Show overdue tasks

```bash
python3 todo.py overdue
```

### Delete a task

```bash
python3 todo.py delete 2
```

## Data

Tasks are saved in `tasks.json` in this folder. Each task has an id, title,
priority, due date, reminder date, done flag, creation date and completion date.
