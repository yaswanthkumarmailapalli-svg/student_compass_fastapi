# Student Compass — Local Demo

## No-login mode
The dashboard opens directly. Username/password forms, token storage, login endpoints, and sign-out actions have been removed. API requests use the same-origin Fetch API without bearer tokens.

## Database
MySQL is the only supported database. Run `database/schema.sql` in MySQL Workbench, then configure `backend/.env` with your MySQL connection URL. SQLite and MongoDB are not used.

## Start
From the project root (Windows):
```bash
py -m venv .venv
.venv\Scripts\activate
pip install -r backend/requirements.txt
cd backend
python app.py
```
Then visit `http://127.0.0.1:8000`.

## JavaScript
The frontend uses Fetch API, async/await, Promises, Promise.all, AbortController, DOM APIs, event listeners, event delegation, FormData, Blob, localStorage, template literals, array methods, and try/catch/finally. See `JAVASCRIPT_CONCEPTS.md`.
