"""The setup form's message for each answer. Only a 401 says the key is wrong (2026-12-25: with no internet, a good key was
called invalid). The function is read out of config_flow.py, so no Home Assistant and no aiohttp are needed."""
import ast
import asyncio
import json
import pathlib
import types
import unittest

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "emergencyapi"
_TREE = ast.parse((_DIR / "config_flow.py").read_text())
_FN = next(n for n in _TREE.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "validate_api_key")


class ClientError(Exception):
    pass


def answer(result):
    """What validate_api_key says when the request ends in `result`: a status, or an exception."""

    class Response:
        status = result

        async def __aenter__(self):
            if isinstance(result, Exception):
                raise result
            return self

        async def __aexit__(self, *_):
            return False

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        def get(self, *_args, **_kw):
            return Response()

    fake = types.SimpleNamespace(ClientSession=Session, ClientTimeout=lambda total: total, ClientError=ClientError)
    scope = {"aiohttp": fake, "API_BASE_URL": "https://example.invalid", "HomeAssistant": object}
    exec(compile(ast.Module([_FN], []), "config_flow.py", "exec"), scope)
    return asyncio.run(scope["validate_api_key"](None, "key"))


class SetupErrors(unittest.TestCase):
    CASES = {200: None, 401: "invalid_auth", 429: "limit_reached", 403: "server_error", 503: "server_error"}

    def test_each_answer_has_its_own_message(self):
        for status, said in self.CASES.items():
            self.assertEqual(answer(status), said, status)
        self.assertEqual(answer(ClientError()), "cannot_connect")
        self.assertEqual(answer(TimeoutError()), "cannot_connect")

    def test_every_message_has_words(self):
        for name in ("strings.json", "translations/en.json"):
            words = json.loads((_DIR / name).read_text())["config"]["error"]
            self.assertEqual(set(words), {"invalid_auth", "cannot_connect", "limit_reached", "server_error"}, name)


if __name__ == "__main__":
    unittest.main()
