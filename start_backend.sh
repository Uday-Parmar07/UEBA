#!/bin/bash
cd /Users/uday/Development/Projects/UEBA
export PYTHONPATH=/Users/uday/Development/Projects/UEBA:$PYTHONPATH
python3 -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
