"""Inspect or reconcile one abandoned token reservation during maintenance."""
import argparse
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--settle-unknown', metavar='RESERVATION_ID')
    parser.add_argument('--all-workers-stopped', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / 'backend'))
    from dotenv import load_dotenv
    load_dotenv(root / '.env', override=False)
    from sqlalchemy import text
    from database.database_backend import database_session, selected_engine
    from services.token_quota import TokenService
    if selected_engine() != 'postgresql':
        raise RuntimeError('PostgreSQL required')
    target = ('search_ai_pro', 'search_ai_user')
    def verify(c):
        if tuple(c.execute(text('SELECT current_database(), current_user')).one()) != target:
            raise RuntimeError('Unexpected database target')
    with database_session(engine='postgresql', read_only=True) as c:
        verify(c)
        policy = c.execute(text('SELECT enforcement_enabled FROM token_policy WHERE id=1')).scalar_one()
        rows = c.execute(text("SELECT id,user_id,feature,model,reserved_tokens,created_at FROM token_reservations WHERE status='pending' ORDER BY created_at LIMIT 100")).mappings().all()
        print('Enforcement:', policy, '| Pending reservations shown:', len(rows))
        for row in rows:
            print(dict(row))
    if not args.settle_unknown:
        print('Read-only inspection. No reservations modified.')
        return
    if not args.all_workers_stopped:
        raise RuntimeError('Stop every web, scheduler and workflow worker first')
    rid = args.settle_unknown
    if input('Type SETTLE ' + rid + ' to charge reserved tokens as unknown: ') != 'SETTLE ' + rid:
        raise RuntimeError('Confirmation did not match')
    from contextlib import contextmanager
    class MaintenanceService(TokenService):
        @contextmanager
        def _session(self):
            with database_session(engine='postgresql', write_lock=True) as c:
                verify(c)
                p = self._policy(c)
                if p['enforcement_enabled'] != 0:
                    raise RuntimeError('Disable enforcement during maintenance')
                row = c.execute(text('SELECT status FROM token_reservations WHERE id=:id'), {'id':rid}).scalar_one()
                if row != 'pending':
                    raise RuntimeError('Reservation is not pending')
                yield c
    result = MaintenanceService().settle(rid, None)
    print('Reconciled:', result['id'], result['status'], 'charged:', result['actual_tokens'])

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('ERROR:', type(exc).__name__, '- inspect configuration and maintenance conditions; no credentials printed.')
        raise SystemExit(1) from None
