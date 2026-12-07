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

## The Windows app (for other PCs)

On other PCs the app runs as `Boletines.exe`, with no Python or uv needed. It is a folder with
`Boletines.exe`, an `_internal\` folder and `LEEME.txt` (Spanish instructions for the person using it),
delivered as `Boletines-vX.Y.Z-windows.zip`.

- **Opening it:** double-click `Boletines.exe`. A console window shows the address and the browser opens.
  Closing the window stops the app. Opening it again while it runs just opens another browser tab. If
  port 8000 is taken by another program, it uses a free one.
- **First run:** Windows SmartScreen warns about an unsigned app. Click "Más información", then
  "Ejecutar de todos modos" (once per version).
- **Data:** it lives in `%LOCALAPPDATA%\Boletines\report_generator.db`, outside the app folder, so
  replacing the folder on an update keeps everything. Each start first copies the database to
  `%LOCALAPPDATA%\Boletines\backups\` (the newest 10 are kept), then runs any migrations.
- **Version:** shown at the bottom of every page (`v0.2.0`). It comes from `src/report_generator/__init__.py`.

### Build the zip on this PC

```
python -m uv run --group build python scripts/build_windows.py
```

It runs the tests, builds with PyInstaller (`packaging/boletines.spec`) and writes
`dist\Boletines-vX.Y.Z-windows.zip` (about 36 MB). Add `--skip-tests` to skip the tests. To try the
build without touching your own data, run `dist\Boletines\Boletines.exe` after setting
`REPORT_GENERATOR_DATABASE_PATH` to a scratch file in that terminal.

### Releasing a fix or a new version

1. Make the change and check it: `python -m uv run pytest`. If you changed the database models, add a
   migration (`python -m uv run alembic revision --autogenerate -m "..."`): his database upgrades
   itself from it on the next start.
2. Bump `__version__` in `src/report_generator/__init__.py` (e.g. `0.2.0` → `0.2.1`).
3. Commit and push, then tag that commit and push the tag:

   ```
   git tag v0.2.1
   git push origin v0.2.1
   ```

   GitHub Actions (`.github/workflows/release.yml`) checks that the tag matches `__version__`, runs the
   tests, builds the zip on Windows and publishes it as a Release. It takes about 5 minutes; follow
   it in the repo's **Actions** tab.
4. Send him https://github.com/neilrcassidy/report-generator-2/releases/latest. He closes the app,
   replaces the folder with the new zip's contents and opens `Boletines.exe` again (the steps are in
   `LEEME.txt`).

Instead of steps 3–4 you can build the zip locally (above) and send it directly.

If an update goes wrong, his previous data is in `%LOCALAPPDATA%\Boletines\backups\`. Copy the newest
file over `report_generator.db` (with the app closed), and send him the previous zip from the
Releases page.
