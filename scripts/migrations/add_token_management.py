"""Run from project root; default read-only, --apply explicitly creates tables."""
import argparse, sys
from pathlib import Path
from dotenv import load_dotenv
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'backend'))
from database.database_backend import database_session, selected_engine
from database.token_schema import migrate

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--apply',action='store_true')
    args=p.parse_args()
    load_dotenv(ROOT/'.env',override=False)
    try:
        print('Engine:',selected_engine())
        with database_session(read_only=not args.apply,write_lock=args.apply) as conn:
            migrate(conn,args.apply)
        print('SUCCESS')
        return 0
    except Exception as exc:
        print('ERROR: migration failed ('+type(exc).__name__+'). Transaction rolled back; review configuration/schema.')
        return 1
if __name__=='__main__': raise SystemExit(main())
