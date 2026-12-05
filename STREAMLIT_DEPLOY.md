# Deploy Smart Study Assistant on Streamlit Community Cloud

1. Put `app.py`, `database.py`, and `requirements.txt` at the root of the GitHub repository.
2. Keep `.env`, `.streamlit/secrets.toml`, `study.db`, and `users.json` out of Git. The included `.gitignore` excludes them.
3. In Streamlit Community Cloud, create an app using the repository, branch, and `app.py` entrypoint.
4. Add this secret in the app's Advanced settings / Secrets, using your newly rotated key:

```toml
GEMINI_API_KEY = "paste-your-new-key-here"
```

The code reads `st.secrets` in the cloud and `.env` for local runs. Do not paste the key into GitHub or chat.

The app's SQLite database is local to its runtime. For persistent multi-user accounts/materials across cloud restarts, connect a hosted database before treating it as a production app.
