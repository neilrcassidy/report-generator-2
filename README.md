# report-generator

Local web app for filling in each student's term report card ("Evaluación del primer/segundo/tercer trimestre") and downloading it as a PDF. It runs on this PC only; nothing is sent anywhere.

## Run the app

Open a terminal (PowerShell) and run:

```
cd C:\Users\Neil\Desktop\Projects\reports\report-generator-2
python -m uv run report-generator
```

The browser opens at http://127.0.0.1:8000. Keep the terminal open while you use the app; press `Ctrl+C` in it to stop the app.

The data is saved in `data\report_generator.db`. Back up that file to keep your students and report cards.

### "uv is not recognized"

uv is installed, but its folder (`C:\Users\Neil\AppData\Roaming\Python\Python312\Scripts`) is not on the PATH, so Windows can't find the `uv` command by itself. You can either:

- **Always use `python -m uv`** instead of `uv`, as above. This works without changing anything.
- **Or add uv to the PATH once** so plain `uv` works. Run this in PowerShell, then close and reopen the terminal:

  ```
  [Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path", "User") + ";C:\Users\Neil\AppData\Roaming\Python\Python312\Scripts", "User")
  ```

  After that, `uv run report-generator` works.

If `python -m uv` also fails with "No module named uv", reinstall it with `python -m pip install --user uv`.

### First time on a new PC

Install the dependencies before the first run (needs internet once):

```
python -m uv sync
```

## Development

### Run with auto-reload

While changing the code, run this from the `report-generator-2` folder instead:

```
python -m uv run uvicorn report_generator.web.app:create_app --factory --reload --reload-include "*.json"
```

It doesn't open the browser: go to http://127.0.0.1:8000 yourself. Press `Ctrl+C` to stop it.

- **Python files and `config\config.json`:** the server restarts by itself when you save.
- **Templates (`.html`), CSS and JS:** just refresh the page (`Ctrl+F5` if the CSS or JS looks stale).

It uses the same `data\report_generator.db` as the normal app and the same port, so don't run both at once (or add `--port 8001`).

### Tests and other commands

Tests: `python -m uv run pytest`. See `CLAUDE.md` for the other development commands and the project conventions (they write `uv ...`; use `python -m uv ...` if uv isn't on your PATH).
