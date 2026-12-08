#!/bin/bash
# Starts the GulfMix backend on your laptop: stops any old copy on port 8000 first.
# Run it from anywhere:  bash "/Users/swayammohite/Downloads/ML PROJECT /ARABIZI/GulfMix/backend/start.sh"
cd "$(dirname "$0")" || exit 1

old=$(lsof -ti:8000 2>/dev/null)
if [ -n "$old" ]; then
  echo "Stopping the old backend on port 8000..."
  kill -9 $old 2>/dev/null
  sleep 1
fi

if [ ! -d .venv ]; then
  echo "Setting up Python for GulfMix (first time only, a few minutes)..."
  python3 -m venv .venv || { echo "Couldn't create the Python environment."; exit 1; }
fi
source .venv/bin/activate
pip install -q -r requirements.txt || { echo "Installing the requirements failed: send a screenshot of the lines above."; exit 1; }

echo ""
echo "Starting GulfMix backend at http://localhost:8000"
echo "Leave this window open. To stop it, press Ctrl + C."
echo ""
exec uvicorn app.main:app --reload --port 8000
