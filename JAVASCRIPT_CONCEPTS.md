# JavaScript Concepts in Student Compass

This project uses plain JavaScript (no frontend framework). The examples below point to working patterns in `frontend/app.js`.

| Concept | How it is used |
|---|---|
| Variables (`const`, `let`) | API configuration, dashboard state, filters and selected records |
| Functions and arrow functions | Rendering, formatting, event handlers and API helpers |
| Template literals | Dynamic HTML rows, labels, messages and query strings |
| Objects and arrays | API configuration, records, filters and dashboard summaries |
| Array methods (`map`, `filter`, `find`, `forEach`) | Building option lists, finding selected records and updating UI |
| DOM selection and manipulation | `getElementById`, `querySelector`, `textContent`, `innerHTML`, `classList` |
| Events | `click`, `input`, `change`, `keydown`, `scroll` listeners |
| Event delegation | A document-level click handler handles elements with `data-action` |
| Fetch API | `fetch()` sends HTTP requests to Flask endpoints |
| Async/await | API calls and dashboard loading functions |
| Promises | `API.request()` returns JSON asynchronously |
| `Promise.all()` | Dashboard panels load their API data concurrently |
| `AbortController` | Cancels requests that exceed the configured timeout |
| Error handling | `try/catch/finally` handles network, server and timeout errors |
| JSON | `JSON.stringify()` sends request bodies; `response.json()` reads responses |
| FormData | File uploads send form fields and selected files |
| File API | Reads selected CSV files before upload |
| Blob and object URLs | Creates downloadable CSV exports and templates |
| localStorage | Remembers theme and navigation preferences |
| Browser APIs | `navigator.clipboard`, `URL`, `window`, `document`, `setTimeout` |
| Optional chaining and nullish coalescing | Safely reads optional API response fields |
| Destructuring and default parameters | API request options and response values |

## Fetch API + async/await pattern
```js
async function loadStudents() {
  try {
    const response = await fetch('/predictions?limit=500');
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const students = await response.json();
    renderRows(students);
  } catch (error) {
    console.error('Could not load students:', error);
  }
}
```

## Concurrent requests with Promise.all
```js
const [health, students, summary] = await Promise.all([
  API.request('/health'),
  API.request('/predictions?limit=500'),
  API.request('/predictions/summary')
]);
```

## FormData upload pattern
```js
const formData = new FormData();
formData.append('file', selectedFile);
const result = await API.request('/predict/batch', {
  method: 'POST', body: formData, isForm: true
});
```
