"""Offline workflow owner propagation tests; no database/provider calls."""
import ast
import os
import sys
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[2]

class WorkflowScopeTests(unittest.TestCase):
    def test_scope(self):
        modules = {name: ModuleType(name) for name in ('services', 'services.token_quota', 'services.token_agent_gateway')}
        modules['services'].__path__ = [str(ROOT/'backend/services')]
        class QuotaDenied(RuntimeError): pass
        modules['services.token_quota'].QuotaDenied = QuotaDenied
        modules['services.token_quota'].TokenService = object
        gateway = modules['services.token_agent_gateway']
        with patch.dict(sys.modules, modules), patch.dict(os.environ, {'NEXUS_TOKEN_AGENT_PILOT':'true'}):
            source = (ROOT/'backend/services/token_agent_gateway.py').read_text(encoding='utf-8-sig')
            exec(compile(source, 'gateway', 'exec'), gateway.__dict__)
            tree = ast.parse((ROOT/'backend/workflows/visual_workflow_engine.py').read_text(encoding='utf-8-sig'))
            fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name=='execute_node')
            seen = []
            def fake(kind, config, previous, trigger):
                seen.append(gateway._owner.get())
                if config.get('fail'): raise RuntimeError('mock failure')
                return {'answer':'ok'}
            ns = dict(AI_NODES={'agent','search'}, execute_ai_node=fake)
            exec(compile(ast.Module(body=[fn], type_ignores=[]),'engine','exec'), ns)
            run = ns['execute_node']
            for uid in (11,22):
                run({'node_type':'agent','config':{'user_id':999}}, {}, [], uid=uid)
                self.assertIsNone(gateway._owner.get())
            self.assertEqual(seen, [(11,'visual_workflow'),(22,'visual_workflow')])
            with self.assertRaises(QuotaDenied): run({'node_type':'agent','config':{}}, {}, [])
            with self.assertRaises(RuntimeError): run({'node_type':'agent','config':{'fail':True}}, {}, [], uid=11)
            self.assertIsNone(gateway._owner.get())
            with gateway.token_agent_scope(22,'outer'):
                with self.assertRaises(QuotaDenied): run({'node_type':'agent','config':{}}, {}, [], uid=11)
                self.assertEqual(gateway._owner.get(), (22,'outer'))
            run({'node_type':'search','config':{}}, {}, [])
            self.assertIsNone(seen[-1])
            with patch.dict(os.environ, {'NEXUS_TOKEN_AGENT_PILOT':'false'}):
                run({'node_type':'agent','config':{}}, {}, [])
                self.assertIsNone(seen[-1])

if __name__ == '__main__': unittest.main()
