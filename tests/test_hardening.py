"""The parts that face hostile input: feed URLs, media types, request bodies."""

import unittest
from unittest import mock

import httpx

from src import library, netguard, stream
from src.providers import podcast
from src.providers.base import ResolvedSource


class NetGuard(unittest.IsolatedAsyncioTestCase):
    def test_only_public_addresses(self):
        for ip in ("127.0.0.1", "10.0.0.1", "192.168.0.16", "169.254.169.254", "100.64.0.1",
                   "::1", "fd00::1", "::ffff:192.168.0.16", "0.0.0.0", "224.0.0.1", "nonsense"):
            self.assertFalse(netguard.is_public(ip), ip)
        for ip in ("1.1.1.1", "2606:4700:4700::1111"):
            self.assertTrue(netguard.is_public(ip), ip)

    async def test_feed_and_cover_refuse_internal_hosts(self):
        for url in ("http://127.0.0.1:1/feed", "http://localhost:1/", "http://[::1]:1/"):
            with self.assertRaises(podcast.FeedUnavailable) as caught:
                await podcast.fetch_feed(url)
            self.assertIsInstance(caught.exception.__cause__, netguard.BlockedAddress)
            self.assertIsNone(await podcast.fetch_image(url))
        await podcast.close()

    async def test_every_redirect_hop_is_checked(self):
        seen = []

        async def check(host):
            seen.append(host)
            if host == "internal":
                raise netguard.BlockedAddress("blocked")

        async def redirect(_self, _request):
            return httpx.Response(302, headers={"location": "http://internal/"})

        with mock.patch.object(netguard, "assert_public", check), \
                mock.patch.object(httpx.AsyncHTTPTransport, "handle_async_request", redirect):
            async with httpx.AsyncClient(
                transport=netguard.GuardedTransport(), follow_redirects=True
            ) as client:
                with self.assertRaises(netguard.BlockedAddress):
                    await client.get("http://public/")
        self.assertEqual(seen, ["public", "internal"])

    async def test_body_limit(self):
        transport = httpx.MockTransport(lambda _r: httpx.Response(200, content=b"x" * 100))
        async with httpx.AsyncClient(transport=transport) as client:
            with self.assertRaises(netguard.TooLarge):
                await netguard.get_limited(client, "http://public/", 99)


class MediaType(unittest.TestCase):
    def relayed(self, mime, upstream):
        response = httpx.Response(200, headers={"content-type": upstream})
        source = ResolvedSource(url="http://x/", provider="podcast", provider_id="1", mime=mime)
        return stream._response_headers(response, source)["content-type"]

    def test_never_a_document(self):
        self.assertEqual(self.relayed("text/html", "text/html"), "audio/mpeg")
        self.assertEqual(self.relayed("text/html", "audio/mp4"), "audio/mp4")
        self.assertEqual(self.relayed("audio/mp4", "video/mp4"), "audio/mp4")


class Library(unittest.IsolatedAsyncioTestCase):
    def test_slim_survives_malformed_fields(self):
        slim = library._slim({"key": "deezer:1", "duration": "abc", "artist": "text", "album": 3})
        self.assertEqual((slim["duration"], slim["artist"]["name"], slim["album"]), (0, "", None))
        self.assertEqual(library.number(float("nan")), 0)
        with self.assertRaises(library.LibraryError):
            library._slim("not a track")

    async def test_add_tracks_counts_only_new_ones(self):
        written = []

        async def executemany(_sql, rows):
            written.extend(rows)

        with mock.patch.multiple(
            library.db,
            fetchval=mock.AsyncMock(side_effect=[7, 1]),
            fetch=mock.AsyncMock(return_value=[{"track_key": "deezer:1"}]),
            executemany=executemany,
            execute=mock.AsyncMock(),
        ):
            added = await library.add_tracks(
                "u", "7", [{"key": "deezer:1"}, {"key": "deezer:2"}, {"key": "deezer:2"}]
            )
        self.assertEqual(added, 1)
        self.assertEqual([(row[1], row[3]) for row in written], [("deezer:2", 1)])


if __name__ == "__main__":
    unittest.main()
