#!/bin/bash
set -e

# Initialize the DB
python init_db.py

# Start the app
uvicorn main:app --reload --host 0.0.0.0 --port 8000
