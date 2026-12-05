# Studywise website

This folder contains a Vercel-ready website conversion of the Streamlit Smart Study Assistant. It has a responsive dashboard, study-material import (PDF/TXT), AI notes, flashcards, quizzes, study chat, teach-back feedback, an exam planner, a focus timer, and local study history.

## Deploy on Vercel

1. Put these website files in the GitHub repository root, keeping `.env`, `study.db`, and `users.json` out of GitHub.
2. Import the repository in Vercel. Choose **Other** if Vercel asks for a framework; the site is served from `index.html` and the AI endpoint is `api/generate.js`.
3. In the Vercel project settings, add `GEMINI_API_KEY` as an environment variable. You can optionally set `GEMINI_MODEL`; the default is `gemini-2.5-flash`.
4. Redeploy after adding the environment variable.

The Gemini key is only read by the server function; it is never included in the browser code. Do not commit `.env`, database files, or user exports.

## Data and accounts

This version keeps study notes, quizzes, plans, and history in the visitor's browser storage. It does not migrate the old SQLite accounts or their data, and it does not have shared accounts or cross-device sync. A persistent database and an authentication provider need to be connected before enabling those features. The website sends study text to Google's Gemini API only when the visitor asks an AI study tool to process it.

## Local preview

The static pages can be opened through a local web server. To exercise `/api/generate`, use Vercel's local development server and provide `GEMINI_API_KEY` as a local environment variable. Never put a real API key in a committed file.
