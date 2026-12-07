"""Test setup: run the pure logic without a database, Drive, Anthropic or torch.

Heavy or networked dependencies are replaced with empty stand-ins *only if they
aren't installed*, so the suite runs fast in CI and still works in a full env.
"""

import importlib.util
import os
import sys
import types

os.environ.setdefault("NEON_DATABASE_URL", "postgresql://test:test@localhost/test")


_STUBBED: set[str] = set()


def _stub(name: str, **attrs) -> None:
    top = name.split(".")[0]
    if name in sys.modules:
        return
    if top not in _STUBBED and importlib.util.find_spec(top) is not None:
        return  # the real package is installed; use it
    _STUBBED.add(top)
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module


class _Placeholder:
    def __init__(self, *args, **kwargs):
        raise RuntimeError("stubbed dependency used in a unit test")


_stub("anthropic", Anthropic=_Placeholder)
_stub("psycopg", Connection=object, connect=_Placeholder)
_stub("pgvector")
_stub("pgvector.psycopg", register_vector=lambda conn: None)
_stub("sentence_transformers", SentenceTransformer=_Placeholder)
_stub("dotenv", load_dotenv=lambda *a, **k: None)
