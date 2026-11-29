#!/bin/sh
# Wait for E8 to finish, then run E9-E11 in order (one scanner at a time, 5 req/s).
cd "$(dirname "$0")/.."
until python -I -c "import json,sys;s=json.load(open('data/state.json',encoding='utf-8'));sys.exit(0 if next(e for e in s['experiments'] if e['id']=='E8')['status']=='done' else 1)"; do sleep 60; done
python -u experiments/scan.py --exp E9 --wordlist experiments/words.txt > experiments/scan_e9.log 2>&1
python -u experiments/scan.py --exp E10 --alphabet digits --length 3 > experiments/scan_e10.log 2>&1
python -u experiments/scan.py --exp E11 --alphabet digits --length 4 > experiments/scan_e11.log 2>&1
