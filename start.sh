#!/bin/bash

# Enterprise Knowledge Assistant Startup Launcher
# This script configures and launches both backend (FastAPI) and frontend (Vite+React) servers.

# Exit on errors
set -e

# Set working directory to project root
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT"

echo "======================================================================"
echo "      ENTERPRISE KNOWLEDGE ASSISTANT - STARTUP LAUNCHER"
echo "======================================================================"

# 1. Setup Backend Python Virtual Environment
echo -e "\n[1/3] Setting up Python backend environment..."
if [ ! -d "backend/.venv" ]; then
    echo "  - Creating virtual environment in backend/.venv..."
    python3 -m venv backend/.venv
fi

echo "  - Verifying Python dependencies..."
# Ensure pip is up to date and requirements are satisfied
backend/.venv/bin/pip install --upgrade pip -q
backend/.venv/bin/pip install -r backend/requirements.txt -q
echo "  - Backend environment ready."

# 2. Setup Frontend Node Modules
echo -e "\n[2/3] Setting up React frontend environment..."
cd frontend
if [ ! -d "node_modules" ]; then
    echo "  - Installing Node.js packages (this may take a minute)..."
    npm install --legacy-peer-deps --no-audit --no-fund
else
    echo "  - Node modules already present."
fi
cd "$PROJECT_ROOT"
echo "  - Frontend environment ready."

# 3. Launch Services
echo -e "\n[3/3] Launching FastAPI and Vite servers..."

# Function to clean up background processes on exit
cleanup() {
    echo -e "\nShutting down servers gracefully..."
    if [ ! -z "$BACKEND_PID" ]; then
        echo "  - Stopping FastAPI server (PID: $BACKEND_PID)..."
        kill $BACKEND_PID 2>/dev/null || true
    fi
    if [ ! -z "$FRONTEND_PID" ]; then
        echo "  - Stopping Vite server (PID: $FRONTEND_PID)..."
        kill $FRONTEND_PID 2>/dev/null || true
    fi
    echo "Done. Goodbye!"
}

# Register cleanup handler for SIGINT (Ctrl+C) and SIGTERM
trap cleanup EXIT

# Launch Backend
echo "  - Starting FastAPI backend on http://127.0.0.1:8000..."
backend/.venv/bin/python backend/run.py > backend_server.log 2>&1 &
BACKEND_PID=$!

# Wait a second for backend to boot and verify it's running
sleep 2.5
if ! kill -0 $BACKEND_PID 2>/dev/null; then
    echo "Error: Backend failed to start. View logs in backend_server.log:"
    cat backend_server.log
    exit 1
fi
echo "  - Backend launched successfully (PID: $BACKEND_PID)."

# Launch Frontend
echo "  - Starting Vite dev server..."
cd frontend
npm run dev &
FRONTEND_PID=$!
cd "$PROJECT_ROOT"

echo -e "\nBoth servers are active! Press Ctrl+C to stop them."
echo "----------------------------------------------------------------------"
echo "  - Frontend URL: http://localhost:5173"
echo "  - Backend API:  http://127.0.0.1:8000"
echo "----------------------------------------------------------------------"

# Keep the script running to keep background services alive
# and await user interrupt
wait
