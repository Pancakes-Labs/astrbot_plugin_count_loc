"""Offline regression coverage for the chat command entry point."""

import importlib
import io
import logging
import sys
import types
import unittest
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

# AstrBot is supplied by the host in production; emulate only its entry-point API.
astrbot = types.ModuleType("astrbot")
api = types.ModuleType("astrbot.api")
api.logger = logging.getLogger("test")
components = types.ModuleType("astrbot.api.message_components")
components.Plain = lambda text: text
components.Node = lambda **kwargs: kwargs
api.message_components = components
event_module = types.ModuleType("astrbot.api.event")
event_module.AstrMessageEvent = object


class Filters:
    def __getattr__(self, name):
        return lambda *args, **kwargs: lambda func: func


event_module.filter = Filters()
provider = types.ModuleType("astrbot.api.provider")
provider.ProviderRequest = object
star = types.ModuleType("astrbot.api.star")
star.Context = object


class Star:
    def __init__(self, context):
        pass


star.Star = Star


class Event:
    def __init__(self, message):
        self.message_str = message

    def get_sender_id(self):
        return "fixture-user"

    def get_self_id(self):
        return "1"

    def plain_result(self, text):
        return text

    def chain_result(self, nodes):
        return nodes[0]["content"][0]


class CommandURLTest(unittest.IsolatedAsyncioTestCase):
    async def test_url_and_slash_branch_reach_real_counter(self):
        with (
            patch.dict(sys.modules),
            patch.object(
                sys, "path", [str(Path(__file__).resolve().parents[2]), *sys.path]
            ),
        ):
            for name in list(sys.modules):
                if name == "astrbot_plugin_count_loc" or name.startswith(
                    "astrbot_plugin_count_loc."
                ):
                    del sys.modules[name]
            for module in (astrbot, api, components, event_module, provider, star):
                sys.modules[module.__name__] = module
            plugin_module = importlib.import_module("astrbot_plugin_count_loc.main")
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("repo-feature/keep.py", "print('ok')\n# comment\n")
                zf.writestr("repo-feature/docs/skip.py", "print('skip')\n")
            plugin = plugin_module.CountLocPlugin(None)
            engine = plugin.repo_client._get_engine()
            engine._download_archive = AsyncMock(return_value=archive.getvalue())
            event = Event(
                "/代码统计 https://github.com/example/repo.git -b feature/foo -i docs"
            )
            replies = [reply async for reply in plugin.code_statistics(event)]
            engine._download_archive.assert_awaited_once_with(
                "https://codeload.github.com/example/repo/zip/refs/heads/feature/foo",
                headers={},
            )
            self.assertIn("example/repo", replies[-1])
            self.assertIn("feature/foo", replies[-1])
            self.assertIn("文件数量: 1", replies[-1])
            self.assertIn("代码行数: 1", replies[-1])
            self.assertIn("注释行数: 1", replies[-1])
            await plugin.terminate()


if __name__ == "__main__":
    unittest.main()
