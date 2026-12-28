# Trip Companion

A Karnataka travel planner and expense tracker built with Flask, SQLite, HTML, CSS and JavaScript.

## Run locally

On Windows, extract the ZIP and double-click `Start Trip Companion.bat`. The first launch creates the Python environment and installs dependencies. Keep the window open while using the app, then visit http://127.0.0.1:5000. Python 3.11 or newer must be installed.

Alternatively, use the manual setup below.

Install Python 3.11 or newer. Open a terminal in this folder and run

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:5000 in your browser. Register an account, then log in to plan trips, record expenses and save demo booking requests. The database is created automatically in `instance/trips.sqlite3`. Keep this folder when moving or backing up the app. Stop the app before copying the database.

On systems without the Windows launcher, use `python3 -m venv .venv` and `.venv/bin/python` in the commands above.

## Project structure

- `app.py` contains the routes and application setup.
- `schema.sql` creates the initial SQL tables and indexes.
- `districts.txt` contains starter destination highlights.
- `templates/` and `static/` contain the pages, styles and browser scripts.
- `tests/` contains automated workflow tests.

Amounts are stored as integer paise to keep totals exact. Each account has its own trips, expenses and booking requests. Saved booking requests are demonstrations and do not reserve rooms. Stay prices and destination suggestions are illustrative.

For a shared expense, expand the optional split section in the manual expense form. Enter the payer and comma-separated participant names. The app divides the amount equally, allocating leftover paise in participant order. Group balances are calculated within the current account using matching names. They do not sync between accounts.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests use temporary databases. Run them after changes to routes, templates or SQL.

## Updating the database

The initial schema is version 1 and `002_expense_shares.sql` adds shared expense tables. For later changes, add numbered SQL files in `migrations/`, starting with `003_description.sql` and so on. The app applies pending migrations in order on startup and records the version in SQLite. Use transactional SQL without explicit transaction commands. Back up the database and test migrations on a copy before updating an existing installation.

## Optional email endpoint

The original `POST /send-email` JSON endpoint accepts `name`, `email` and `message`. To enable delivery, set `SMTP_HOST`, `SMTP_PORT` (default 587), `EMAIL_USER` and `EMAIL_PASS` in the environment. Without these settings it returns a configuration message. No email service is needed for the travel features.

## Serving

For a local server using Waitress, run

```powershell
.\.venv\Scripts\python.exe -m waitress --listen=127.0.0.1:5000 --call app:create_app
```

The app generates a local session key in `instance/`. You can supply `TRIP_SECRET_KEY` through the environment. Set `PORT` to change the development server port. The bundled app is intended for local use. Public deployment requires additional operational configuration and review.
