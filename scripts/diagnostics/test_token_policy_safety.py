
"""Offline regression tests for disabled-pilot policy gate (no real DB/API)."""
import sys
from pathlib import Path
from contextlib import contextmanager
from unittest.mock import patch, Mock
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
from services import token_quota as q
from services import token_agent_gateway as agent, token_chat_gateway as chat, token_direct_gateway as direct

class Safety(unittest.TestCase):
    def test_policy_gate(self):
        c = Mock(); c.dialect.name = 'postgresql'
        @contextmanager
        def session(**kw):
            self.assertTrue(kw['read_only']); yield c
        with patch.object(q,'database_session',session):
            c.execute.return_value.scalar_one.return_value = 0
            q.require_unmetered_allowed()
            c.execute.return_value.scalar_one.return_value = 1
            with self.assertRaises(q.QuotaDenied): q.require_unmetered_allowed()
            c.execute.side_effect = RuntimeError('offline')
            with self.assertRaises(q.QuotaDenied): q.require_unmetered_allowed()
    def test_all_disabled_pilots_fail_closed(self):
        client = Mock()
        with patch.dict('os.environ', {'NEXUS_TOKEN_AGENT_PILOT':'false','NEXUS_TOKEN_CHAT_PILOT':'false','NEXUS_TOKEN_DIRECT_PILOT':'false'}), patch.object(q,'require_unmetered_allowed',side_effect=q.QuotaDenied('blocked')):
            with self.assertRaises(q.QuotaDenied): agent.metered_agent_generate(client,agent_name='test',model='m',provider_model='m',contents='x',config=None)
            with self.assertRaises(q.QuotaDenied): list(chat.metered_chat_stream(client,user_id=1,model='m',provider_model='m',contents='x',config=None,input_text='x'))
            with self.assertRaises(q.QuotaDenied): direct.metered_request_generate(client,feature='test',model='m',contents='x',config=None)
        self.assertEqual(client.mock_calls,[])
    def test_ist_boundary(self):
        from datetime import datetime, timezone
        self.assertEqual(q._day_start(datetime(2026,12,16,18,29,59,tzinfo=timezone.utc)), '2026-12-15T18:30:00.000000+00:00')
        self.assertEqual(q._day_start(datetime(2026,12,16,18,30,0,tzinfo=timezone.utc)), '2026-12-16T18:30:00.000000+00:00')

if __name__ == '__main__': unittest.main()
