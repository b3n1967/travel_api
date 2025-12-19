# Travel Planner API (FastAPI)

A FastAPI Travel Planner API that stores Users, Destinations, Trips, and Profiles in SQLite and integrates external APIs for Weather, Attractions, and Events. Protected endpoints require an access token header.

## Tech Stack
- Python 3.11+
- FastAPI + Uvicorn
- SQLModel + SQLite
- httpx
- GitHub Actions CI

## Setup (Windows)
```bash
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
