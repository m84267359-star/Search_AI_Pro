"""Offline estimate and gateway tests. No API calls or database writes."""
import sys
from pathlib import Path
from io import BytesIO
from types import SimpleNamespace as NS
from unittest.mock import Mock
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
from PIL import Image
from services.token_estimation import reservation_estimate, thinking_allowance, usage_total
from services.token_chat_gateway import metered_chat_stream
from services.token_agent_gateway import metered_agent_generate, token_agent_scope
from services.token_quota import QuotaDenied


def cfg(level=None, budget=None):
    return NS(max_output_tokens=128, system_instruction='rules', thinking_config=NS(thinking_level=level, thinking_budget=budget))


def content(w, h):
    buf = BytesIO()
    Image.new('RGB', (w, h), 'white').save(buf, format='JPEG')
    return [NS(role='user', parts=[NS(text='hello'), NS(text=None, inline_data=NS(data=buf.getvalue(), mime_type='image/jpeg'))])]


class EstimationTests(unittest.TestCase):
    def test_text_and_thinking(self):
        self.assertEqual(reservation_estimate('hello', cfg('minimal')), 2186)
        self.assertEqual(thinking_allowance(cfg('low')), 4096)
        self.assertEqual(thinking_allowance(cfg('medium')), 8192)
        self.assertEqual(thinking_allowance(cfg('high')), 16384)
        self.assertEqual(thinking_allowance(cfg('xhigh')), 32768)
        self.assertEqual(thinking_allowance(cfg()), 8192)
        self.assertEqual(thinking_allowance(cfg(budget=512)), 512)
        self.assertEqual(thinking_allowance(cfg(budget=-1)), 8192)
        with self.assertRaises(QuotaDenied): thinking_allowance(cfg('bad'))
        with self.assertRaises(QuotaDenied): reservation_estimate('x', NS(max_output_tokens=0))
    def test_images_and_payload(self):
        small = reservation_estimate(content(100,100), cfg('minimal'), has_image=True)
        large = reservation_estimate(content(1600,1600), cfg('minimal'), has_image=True)
        self.assertEqual(large-small, 5376)
        with self.assertRaises(QuotaDenied): reservation_estimate(content(100,100), cfg(), has_image=False)
        with self.assertRaises(QuotaDenied): reservation_estimate('hello', cfg(), has_image=True)
        with self.assertRaises(QuotaDenied): reservation_estimate(content(1601,100), cfg(), has_image=True)
        with self.assertRaises(QuotaDenied): reservation_estimate([NS(role='user',parts=[NS(file_data='remote')])], cfg())
    def test_usage_metadata(self):
        self.assertEqual(usage_total(NS(total_token_count=100,prompt_token_count=30,candidates_token_count=20,thoughts_token_count=50,cached_content_token_count=10)), 100)
        self.assertIsNone(usage_total(NS(total_token_count=10,prompt_token_count=30)))
        self.assertIsNone(usage_total(NS(total_token_count=None)))
        self.assertIsNone(usage_total(NS(total_token_count=True)))
    def test_chat_image_and_usage(self):
        client=Mock(); service=Mock(); service.reserve.return_value='r'
        data=content(1600,1600); config=cfg('medium')
        client.models.generate_content_stream.return_value=iter([NS(usage_metadata=NS(total_token_count=500, prompt_token_count=300, candidates_token_count=50, thoughts_token_count=150))])
        opts=dict(user_id=1,model='test',provider_model='test',contents=data,config=config,input_text='hello',has_image=True,service=service)
        list(metered_chat_stream(client,**opts))
        service.reserve.assert_called_once_with(1,'chat','test',22954)
        service.settle.assert_called_once_with('r',500)
        service.reset_mock(); client.reset_mock(); service.reserve.side_effect=QuotaDenied('limit')
        with self.assertRaises(QuotaDenied): list(metered_chat_stream(client,**opts))
        client.models.generate_content_stream.assert_not_called()
    def test_agent_overage_not_clipped(self):
        client=Mock(); service=Mock(); service.reserve.return_value='r'
        client.models.generate_content.return_value=NS(usage_metadata=NS(total_token_count=3000))
        with token_agent_scope(1,'test'):
            metered_agent_generate(client,agent_name='test',model='test',provider_model='test',contents='hello',config=cfg('minimal'),service=service)
        service.reserve.assert_called_once_with(1,'test:test','test',2186)
        service.settle.assert_called_once_with('r',3000)
    def test_missing_final_usage(self):
        client=Mock(); service=Mock(); service.reserve.return_value='r'
        client.models.generate_content_stream.return_value=iter([NS(usage_metadata=NS(total_token_count=10)), NS(usage_metadata=NS(total_token_count=None))])
        list(metered_chat_stream(client,user_id=1,model='test',provider_model='test',contents='hello',config=cfg(),input_text='hello',service=service))
        service.settle.assert_called_once_with('r',None)

if __name__ == '__main__': unittest.main()
