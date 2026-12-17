"""Offline wrapper tests, using mocked dependencies; no database or provider."""
import os, sys, types, unittest
from pathlib import Path
from contextlib import contextmanager
from unittest.mock import patch, Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'backend'))

class Denied(RuntimeError): pass

class Tests(unittest.TestCase):
    def test_wrapper(self):
        from importlib.util import spec_from_file_location, module_from_spec
        scope_calls=[]
        @contextmanager
        def scope(uid, feature):
            scope_calls.append((uid,feature)); yield
        agent=types.ModuleType('services.token_agent_gateway'); agent.token_agent_scope=scope; agent.metered_agent_generate=Mock(return_value='metered')
        quota=types.ModuleType('services.token_quota'); quota.QuotaDenied=Denied
        quota.require_unmetered_allowed=Mock()
        flask=types.ModuleType('flask'); flask.has_request_context=Mock(return_value=True)
        login=types.ModuleType('flask_login'); login.current_user=types.SimpleNamespace(id='42',is_authenticated=True)
        router=types.ModuleType('core.model_router'); router.provider_model_id=lambda m:'provider'; router.explicit_thinking_level=lambda m:None
        genai=types.ModuleType('google.genai'); genai.types=types.SimpleNamespace(GenerateContentConfig=lambda **kw:types.SimpleNamespace(**kw))
        google=types.ModuleType('google'); google.genai=genai
        mods={'services.token_agent_gateway':agent,'services.token_quota':quota,'flask':flask,'flask_login':login,'core.model_router':router,'google':google,'google.genai':genai}
        with patch.dict(sys.modules,mods), patch.dict(os.environ,{'NEXUS_TOKEN_DIRECT_PILOT':'false','NEXUS_TOKEN_AGENT_PILOT':'false'}):
            spec=spec_from_file_location('direct_test',Path(__file__).resolve().parents[2]/'backend/services/token_direct_gateway.py'); mod=module_from_spec(spec); spec.loader.exec_module(mod)
            client=Mock(); client.models.generate_content.return_value='legacy'
            def call(): return mod.metered_request_generate(client,feature='code',model='alias',contents='prompt',config={'max_output_tokens':100})
            self.assertEqual(call(),'legacy')
            quota.require_unmetered_allowed.assert_called_once_with()
            client.models.generate_content.reset_mock()

            # Active enforcement must reject unmetered requests.
            quota.require_unmetered_allowed.side_effect=Denied('Enforcement active')
            with self.assertRaises(Denied):
                call()
            client.models.generate_content.assert_not_called()

            # Unavailable policy must also reject unmetered requests.
            quota.require_unmetered_allowed.side_effect=Denied('Policy unavailable')
            with self.assertRaises(Denied):
                call()
            client.models.generate_content.assert_not_called()
            quota.require_unmetered_allowed.side_effect=None
            os.environ['NEXUS_TOKEN_DIRECT_PILOT']='true'
            with self.assertRaises(Denied): call()
            os.environ['NEXUS_TOKEN_AGENT_PILOT']='true'; flask.has_request_context.return_value=False
            with self.assertRaises(Denied): call()
            flask.has_request_context.return_value=True; login.current_user.is_authenticated=False
            with self.assertRaises(Denied): call()
            login.current_user.is_authenticated=True
            self.assertEqual(call(),'metered'); self.assertEqual(scope_calls,[(42,'code')]); self.assertEqual(agent.metered_agent_generate.call_args.kwargs['provider_model'],'provider'); self.assertEqual(agent.metered_agent_generate.call_args.kwargs['config'].max_output_tokens,100)
            client.models.generate_content.assert_not_called()
            agent.metered_agent_generate.side_effect=Denied('quota')
            with self.assertRaises(Denied): call()
            client.models.generate_content.assert_not_called()

if __name__=='__main__': unittest.main()
