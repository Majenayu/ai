# JARVIS_GM

Gmail-reading voice bot (Node.js).

## Setup
1. `npm install`
2. Create your own Google OAuth desktop client (Gmail API, scope `gmail.modify`) and save it as `credentials.json` in this folder. **Never commit** `credentials.json` or `token.json`; both are git-ignored. See `.env.example`.
3. `npm start` (serves the web UI at http://127.0.0.1:3000).

## Web UI
Minimal: `/command` accepts only `hello`; `/logs` shows spoken output. Gmail actions (report/delete) are not exposed over HTTP. Commands are exact-match only.
