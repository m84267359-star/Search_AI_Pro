"""Offline gateway tests: fake provider + fake ledger, no API/DB access."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
from services.token_chat_gateway import metered_chat_stream, QuotaDenied


def run():
    service=Mock(); service.reserve.return_value='r1'
    client=Mock()
    chunk=NS(usage_metadata=NS(total_token_count=42))
    opts=dict(user_id=7, model='profile', provider_model='provider', contents=['hi'], config=NS(max_output_tokens=100), input_text='hi', service=service)
    client.models.generate_content_stream.return_value=iter([chunk])
    assert list(metered_chat_stream(client, **opts)) == [chunk]
    service.reserve.assert_called_once_with(7,'chat','profile',9318)
    service.settle.assert_called_once_with('r1',42)
    assert client.models.generate_content_stream.call_args.kwargs['model']=='provider'
    service.reset_mock(); client.reset_mock()
    service.reserve.side_effect=QuotaDenied('daily limit')
    try: list(metered_chat_stream(client, **opts))
    except QuotaDenied: pass
    else: raise AssertionError('Quota denial swallowed')
    client.models.generate_content_stream.assert_not_called()
    service.settle.assert_not_called()
    service.reserve.side_effect=None
    service.reset_mock(); client.reset_mock()
    client.models.generate_content_stream.return_value=iter([chunk,chunk])
    gen=metered_chat_stream(client, **opts); next(gen); gen.close()
    service.settle.assert_called_once_with('r1',None)
    service.reset_mock(); client.models.generate_content_stream.side_effect=RuntimeError('provider failure')
    try: list(metered_chat_stream(client, **opts))
    except RuntimeError: pass
    else: raise AssertionError('Provider error swallowed')
    service.settle.assert_called_once_with('r1',None)
    print('PASS: successful settlement, quota denial before API, stream cancellation, provider failure, profile mapping')

if __name__=='__main__': run()


import unittest

class ChatGatewayTests(unittest.TestCase):
    def test_chat_gateway(self):
        run()
