# TrackMe

Local-only Windows desktop time tracking app with SQLite storage and PySide6 UI.

## Run

1. Create and activate a virtual environment.
2. Install dependencies:
   `pip install -r requirements.txt`
3. Start app:
   `python main.py`
4. Run tests:
   `pytest -q`

## Data location

- DB: `%LOCALAPPDATA%\\TrackMe\\tracker.db`
- Logs: `%LOCALAPPDATA%\\TrackMe\\logs\\app.log`

## Notes

- Excel workbook detection uses COM (`pywin32`) and falls back to title parsing.
- Browser URL detection uses UI Automation (`uiautomation`) and falls back to title heuristics.
- Simulation mode is available from Settings for API-free testing.
