"""Offline fake-provider tests; no actual database or API calls."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from services.token_agent_gateway import metered_agent_generate, token_agent_scope, QuotaDenied


class Service:
    def __init__(self, deny=False, disabled=False, fail_settle=False):
        self.calls = []
        self.deny = deny
        self.disabled = disabled
        self.fail_settle = fail_settle
    def reserve(self, *args):
        self.calls.append(('reserve', *args))
        if self.deny:
            raise QuotaDenied('daily limit')
        return None if self.disabled else str(len(self.calls))
    def settle(self, rid, actual):
        self.calls.append(('settle', rid, actual))
        if self.fail_settle:
            raise RuntimeError('database failure')


class Provider:
    def __init__(self, total=123, fail=False):
        self.calls = []
        self.models = self
        self.total = total
        self.fail = fail
    def generate_content(self, **kw):
        self.calls.append(kw)
        if self.fail:
            raise RuntimeError('provider failed')
        return SimpleNamespace(text='answer', usage_metadata=SimpleNamespace(total_token_count=self.total))


def expect_error(kind, func):
    try:
        func()
    except kind:
        return
    raise AssertionError('Expected ' + kind.__name__)


def call(p, service=None):
    return metered_agent_generate(p, agent_name='Coding Agent', model='gemini-4-hydrogen-medium',
        provider_model='gemini-4-hydrogen', contents='hello', config=SimpleNamespace(system_instruction='rules', max_output_tokens=512), service=service)


def main():
    with patch.dict(os.environ, {'NEXUS_TOKEN_AGENT_PILOT':'false'}):
        with patch('services.token_quota.require_unmetered_allowed') as gate:
            p=Provider(); assert call(p).text=='answer' and len(p.calls)==1
            gate.assert_called_once_with()
        s=Service(); p=Provider()
        expect_error(QuotaDenied, lambda: call(p,s)); assert not p.calls and not s.calls
        with token_agent_scope(7,'agent:coding'):
            r=call(p,s); assert r.text=='answer'
            assert s.calls[0]==('reserve',7,'agent:coding:Coding Agent','gemini-4-hydrogen-medium',9738)
            assert s.calls[1]==('settle','1',123)
            assert p.calls[0]['model']=='gemini-4-hydrogen'
            # Two calls (e.g. fallback) must each reserve and settle independently.
            call(p,s); assert s.calls[2][0]=='reserve' and s.calls[3]==('settle','3',123)
            denied=Service(deny=True); p2=Provider(); expect_error(QuotaDenied,lambda:call(p2,denied)); assert not p2.calls
            p3=Provider(fail=True); s3=Service(); expect_error(RuntimeError,lambda:call(p3,s3)); assert s3.calls[-1]==('settle','1',None)
            s4=Service(); call(Provider(total=None),s4); assert s4.calls[-1]==('settle','1',None)
            s5=Service(disabled=True); call(Provider(),s5); assert s5.calls[-1]==('settle',None,123)
            s6=Service(fail_settle=True); p6=Provider(); expect_error(RuntimeError,lambda:call(p6,s6)); assert len(p6.calls)==1
            def wrong_owner():
                with token_agent_scope(8,'agent:other'):
                    pass
            expect_error(QuotaDenied,wrong_owner)
        expect_error(QuotaDenied,lambda:call(Provider(),Service()))
        with token_agent_scope(8,'scheduled:email'):
            other=Service(); call(Provider(),other); assert other.calls[0][1]==8
    with patch.dict(os.environ, {'NEXUS_TOKEN_AGENT_PILOT':'true'}):
        p=Provider(); expect_error(QuotaDenied,lambda:call(p)); assert not p.calls
    print('PASS: pilot disabled, trusted owner scope/reset, separate users, per-attempt reservation and settlement, pre-API denial, unknown usage, provider failure, settlement failure, profile mapping')

if __name__=='__main__':
    main()
