#!/bin/bash
set -e
cd "$(dirname "$0")"
source .venv/bin/activate
# Bind to all interfaces so phone on same WiFi can access
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
