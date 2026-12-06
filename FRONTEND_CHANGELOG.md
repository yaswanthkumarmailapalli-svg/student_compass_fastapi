# Change Log — No-login MySQL Demo

- Removed the username/password login overlay and login API flow.
- Removed browser token storage, bearer-token headers, automatic re-login, and sign-out action.
- Removed backend API authentication middleware and login route from the Flask app.
- Standardized the delivered application on Flask + MySQL + PyMySQL.
- Removed SQLite database files and SQLite schema support from the delivered runtime.
- Added `/health` endpoint for MySQL connectivity status.
- Added `JAVASCRIPT_CONCEPTS.md` covering Fetch API, async/await, Promises, DOM, events, FormData, Blob, and related topics.
