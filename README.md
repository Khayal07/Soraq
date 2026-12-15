# Soraq

Natural-language search for nearby places in Baku. Work in progress.

## Setup

Requirements: Docker, Python 3.12.

1. Copy `.env.example` to `.env`.
2. Start the database: `docker compose up -d --wait`
3. Install the backend:

   ```
   cd backend
   python -m venv .venv
   source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   ```

Place data © OpenStreetMap contributors, available under the
[Open Database License](https://www.openstreetmap.org/copyright).
