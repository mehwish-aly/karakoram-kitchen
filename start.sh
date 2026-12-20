#!/usr/bin/env bash
set -e
echo "Starting Karakoram Kitchen online food ordering website..."
(sleep 1 && (xdg-open "http://127.0.0.1:8000" 2>/dev/null || open "http://127.0.0.1:8000" 2>/dev/null)) &
python3 server.py
