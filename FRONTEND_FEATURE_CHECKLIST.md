# Student Compass — Feature Checklist

- [x] Dashboard opens without username, password, account, token, or login prompt.
- [x] Frontend API calls use Fetch API with async/await, Promise handling, timeouts, and error feedback.
- [x] Dashboard data is requested from the Flask backend; it is not hardcoded as a fake student roster.
- [x] MySQL is the only supported database; schema is in `database/schema.sql`.
- [x] Prediction, review queue, intervention, governance, and scholarship routes are connected to SQL-backed backend endpoints.
- [x] JavaScript concept map and examples are documented in `JAVASCRIPT_CONCEPTS.md`.
- [ ] Configure a local MySQL password in `backend/.env` and run the schema before launching.
- [ ] Verify the included model and metrics in the target Python environment.
- [ ] Configure and test approved SMTP delivery only if email functionality is needed.

## Safety note
This no-login build is intended for a local demonstration only. Do not expose it to the public internet or use real student records without institution-approved authentication, authorization, privacy controls, and security review.
