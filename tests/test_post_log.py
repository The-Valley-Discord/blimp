"""Exercise the logging path without a database or Discord connection."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

import discord

from blimp import Blimp


class PostLogTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.bot = Mock(Context=Blimp.Context)
        self.bot.database.execute.return_value.fetchone.return_value = {
            "channel_oid": 1
        }
        self.bot.objects.by_oid.return_value = {"tc": 2}
        self.send = self.bot.get_channel.return_value.send = AsyncMock()

    async def log(self, **kwargs):
        self.send.reset_mock()
        await Blimp.post_log(self.bot, Mock(id=3), **kwargs)
        return [call.kwargs["embed"] for call in self.send.await_args_list]

    async def test_field_at_limit(self):
        embed = discord.Embed().add_field(name="New", value="a" * 1024)
        (page,) = await self.log(embed=embed)
        self.assertEqual(page.to_dict(), embed.to_dict())

    async def test_long_post(self):
        text = "a" * 1024 + "b"
        embed = discord.Embed().add_field(name="New", value=text)
        (page,) = await self.log(embed=embed)
        self.assertEqual([f.value for f in page.fields], ["a" * 1024, "b"])
        self.assertEqual(embed.fields[0].value, text)

    async def test_edit_preserves_both_versions_across_messages(self):
        embed = discord.Embed(description="Edited a post", color=0xF9AE36)
        versions = {"Old": "abcd" * 1000, "New": "efgh" * 1000}
        for name, text in versions.items():
            embed.add_field(name=name, value=text, inline=False)

        pages = await self.log(embed=embed)
        self.assertEqual(len(pages), 2)
        for page in pages:
            self.assertLessEqual(len(page), 6000)
            self.assertEqual(page.description, embed.description)
            self.assertEqual(page.color, embed.color)
        fields = [field for page in pages for field in page.fields]
        for field in fields:
            self.assertLessEqual(len(field.value), 1024)
            self.assertFalse(field.inline)
        for name, text in versions.items():
            self.assertEqual("".join(f.value for f in fields if f.name == name), text)

    async def test_split_respects_field_count(self):
        embed = discord.Embed()
        for i in range(24):
            embed.add_field(name=str(i), value="a")
        embed.add_field(name="New", value="b" * 1025)
        pages = await self.log(embed=embed)
        self.assertEqual([len(page.fields) for page in pages], [25, 1])

    async def test_total_limit_includes_field_names_and_description(self):
        for extra, expected_pages in [(0, 1), (1, 2)]:
            with self.subTest(extra=extra):
                embed = discord.Embed(description="x" * (980 + extra))
                for _ in range(5):
                    embed.add_field(name="Text", value="y" * 1000)
                pages = await self.log(embed=embed)
                self.assertEqual(len(pages), expected_pages)
                self.assertTrue(all(len(page) <= 6000 for page in pages))
                self.assertEqual(sum(len(page.fields) for page in pages), 5)

    async def test_large_header_leaves_too_little_room_for_one_field(self):
        embed = discord.Embed(description="x" * 4096)
        embed.set_footer(text="y" * 950)
        embed.add_field(name="New", value="z" * 1024)
        pages = await self.log(embed=embed)
        self.assertTrue(all(len(page) <= 6000 for page in pages))
        self.assertEqual(pages[0].description, embed.description)
        self.assertEqual(pages[0].footer.text, embed.footer.text)
        values = [field.value for page in pages for field in page.fields]
        self.assertEqual("".join(values), "z" * 1024)

    async def test_plain_text_log(self):
        (page,) = await self.log(msg="Hello")
        self.assertEqual(page.description, "Hello\n")
