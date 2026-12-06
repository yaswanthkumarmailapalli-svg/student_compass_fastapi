# Student Compass — Windows backend setup

## Why the old setup failed
- The project uses a verified model artifact created with **scikit-learn 1.7.2**. Your installed Python 3.14 is not a suitable environment for this pinned model/dependency set; pip attempted a source build and failed.
- Opening `frontend/index.html` directly (`file:///...`) bypasses Flask. Relative API requests then fail with **Failed to fetch**. Open the app through Flask at `http://127.0.0.1:8000`.

## Recommended setup
1. Install **Python 3.12 (64-bit)**. Keep Python 3.14 installed; no need to uninstall it.
2. Start MySQL Server in MySQL Workbench/Services.
3. In MySQL Workbench, open and execute `database/schema.sql`.
4. Edit `backend/.env` and replace `YOUR_MYSQL_PASSWORD` with your actual MySQL password.
5. From the extracted project root, right-click `START_STUDENT_COMPASS.ps1` and choose **Run with PowerShell**, or run:
   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\START_STUDENT_COMPASS.ps1
   ```
   The script creates a separate `.venv312`, installs the pinned requirements, and starts Flask.
6. Open **http://127.0.0.1:8000**. Do not open `frontend/index.html` directly.
7. Keep the terminal window open while using the site.

## Manual setup (if preferred)
Run from the project root:
```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
```
Then edit `backend/.env`, execute `database/schema.sql` in MySQL Workbench, and run:
```powershell
cd backend
python app.py
```
Open http://127.0.0.1:8000.

## Expected checks
- Flask terminal should show it is serving on `http://127.0.0.1:8000`.
- Visit `http://127.0.0.1:8000/health`. A working database should return JSON with `"database":"connected"`.
- If it says `unavailable`, check that MySQL Server is running, the password in `backend/.env` is correct, and the schema was executed.
- An empty dashboard (`0` records) is normal until you assess students or import a batch. It is different from an API connection failure.

## Important
This project is configured for MySQL only. Do not open the frontend file directly, and do not use the existing Python 3.14 `.venv` for this pinned model.
