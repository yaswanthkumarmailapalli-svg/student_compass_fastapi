# Student Compass

Student Compass is an open-access local demonstration dashboard for student dropout-risk review and supportive intervention planning. **No username, password, account, or login is required.**

## Technology
- Frontend: HTML, CSS, vanilla JavaScript.
- Backend: Python Flask (primary launch path).
- Database: **MySQL only**, using parameterized SQL and PyMySQL. No MongoDB, SQLite, or other database is used.
- Prediction: included Random Forest model artifact and feature manifest.

## Run on Windows
1. Install Python 3.10+ and MySQL Server.
2. Open MySQL Workbench and run `database/schema.sql` (it creates and selects `dropout_predictor`).
3. Edit `backend/.env` and replace `YOUR_MYSQL_PASSWORD` with your local MySQL password.
4. Open a terminal in the project folder and run:
   ```bash
   py -m venv .venv
   .venv\Scripts\activate
   pip install -r backend/requirements.txt
   cd backend
   python app.py
   ```
5. Open **http://127.0.0.1:8000**. The dashboard opens directly without asking for credentials.

The Flask server serves the frontend and API from one address. Keep MySQL running before starting the app.

## JavaScript concepts used
See `JAVASCRIPT_CONCEPTS.md` for the project map, including Fetch API, async/await, Promises, Promise.all, AbortController, DOM manipulation, events, event delegation, FormData, File API, Blob downloads, localStorage, template literals, array methods, and error handling.

## Important
This is a demonstration system. Risk scores are decision-support signals and must not be used as the sole basis for academic decisions. Do not expose this no-login demo to the public internet or use real student records without adding institution-approved access controls and privacy safeguards.
