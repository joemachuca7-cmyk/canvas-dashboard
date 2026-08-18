# Canvas Dashboard

A cleaner view of your upcoming Canvas assignments, served locally.

## Setup

1. Copy `config.example.json` to `config.json`.
2. In Canvas, go to **Account > Settings** and click **+ New Access Token**.
3. Paste your Canvas domain (e.g. `yourschool.instructure.com`) and the token into `config.json`.
4. Run the server:

   ```bash
   python3 app.py
   ```

5. Open [http://localhost:5050](http://localhost:5050).

`config.json` holds a personal access token and is gitignored — never commit it.
