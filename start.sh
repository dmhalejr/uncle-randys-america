#!/bin/bash
set -e
cd /home/sprite/randy
set -a; source .env; set +a
pip install -q -r requirements.txt
exec uvicorn main:app --host 0.0.0.0 --port 8080 --proxy-headers
