"""Offline regression tests for logging long BLIMP posts (issue #19)."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from blimp.cogs import tools as tools_module

EMBED_FIELD_LIMIT = 1024
LONG_TEXT = "x" * 1500
OLD_TEXT = "y" * 1300


class _FakeTextChannel:
    """Minimal stand-in for discord.TextChannel used by the create branch."""

    def __init__(self):
        self.guild = SimpleNamespace(id=1)
        self.channel = SimpleNamespace(id=2, name="general")
        self.id = 3
        self.jump_url = "https://discord.example/channels/1/2/3"
        self.send = AsyncMock(
            return_value=SimpleNamespace(
                channel=self.channel,
                id=4,
                jump_url="https://discord.example/channels/1/2/4",
            )
        )


def _make_ctx():
    ctx = MagicMock()
    ctx.privileged_modify.return_value = True
    ctx.author = "tester"
    ctx.Color = SimpleNamespace(I_GUESS=0)
    ctx.message.add_reaction = AsyncMock()
    ctx.bot.post_log = AsyncMock()
    ctx.database.execute.return_value.fetchone.return_value = {"text": OLD_TEXT}
    return ctx


def _run_post(ctx, where, text):
    """Invoke the Tools.post command callback directly, without a bot."""
    return asyncio.run(tools_module.Tools.post.callback(None, ctx, where, text=text))


class ClipLogValueTests(unittest.TestCase):
    """The log preview helper respects Discord's embed field limit."""

    def test_short_value_is_unchanged(self):
        value = "z" * EMBED_FIELD_LIMIT
        self.assertEqual(tools_module.clip_log_value(value), value)

    def test_long_value_is_cut_to_the_limit_with_ellipsis(self):
        clipped = tools_module.clip_log_value(LONG_TEXT)
        self.assertEqual(len(clipped), EMBED_FIELD_LIMIT)
        self.assertTrue(clipped.endswith("…"))
        self.assertEqual(clipped[:-1], LONG_TEXT[: EMBED_FIELD_LIMIT - 1])


class PostLoggingTests(unittest.TestCase):
    """Posting or editing a long BLIMP post must not break its audit log."""

    def test_creating_a_long_post_logs_a_truncated_new_value(self):
        ctx = _make_ctx()
        where = _FakeTextChannel()
        with (
            patch.object(tools_module.discord, "TextChannel", _FakeTextChannel),
            patch.object(tools_module, "create_message_dict", return_value={}),
        ):
            _run_post(ctx, where, LONG_TEXT)

        where.send.assert_awaited_once()
        ctx.bot.post_log.assert_awaited_once()
        embed = ctx.bot.post_log.await_args.kwargs["embed"]
        self.assertEqual([field.name for field in embed.fields], ["New"])
        self.assertEqual(len(embed.fields[0].value), EMBED_FIELD_LIMIT)
        self.assertTrue(embed.fields[0].value.startswith(LONG_TEXT[: EMBED_FIELD_LIMIT - 1]))
        self.assertTrue(embed.fields[0].value.endswith("…"))

    def test_editing_a_long_post_logs_truncated_old_and_new_values(self):
        ctx = _make_ctx()
        where = SimpleNamespace(
            guild=SimpleNamespace(id=1),
            channel=SimpleNamespace(id=2, name="general"),
            id=3,
            jump_url="https://discord.example/channels/1/2/3",
            edit=AsyncMock(),
        )
        with patch.object(tools_module, "create_message_dict", return_value={}):
            _run_post(ctx, where, LONG_TEXT)

        where.edit.assert_awaited_once()
        ctx.bot.post_log.assert_awaited_once()
        embed = ctx.bot.post_log.await_args.kwargs["embed"]
        self.assertEqual([field.name for field in embed.fields], ["Old", "New"])
        for field, original in zip(embed.fields, (OLD_TEXT, LONG_TEXT)):
            with self.subTest(field=field.name):
                self.assertEqual(len(field.value), EMBED_FIELD_LIMIT)
                self.assertTrue(field.value.endswith("…"))
                self.assertEqual(field.value[:-1], original[: EMBED_FIELD_LIMIT - 1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
