"""Official client protocol, permanent IDs and the one-way import boundary."""

import concurrent.futures
import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from adapter import identity, server
from test_adapter import AMAP, LAT, LON, OSM, USER_AGENT, serving


def snapshot():
    return {"version": 1, "count": 2, "reserved": 100,
            "rows": [
                {"osm_id": -7, "osm_type": "node", "lat": "39.9088230", "lon": LON,
                 "data": {"osm_id": -7, "osm_type": "node", "lat": LAT, "lon": LON,
                          "metadata": {"version": 1, "outside_mainland": False}}},
                {"osm_id": 17, "osm_type": "way", "lat": LAT, "lon": LON,
                 "data": {"display_name": "History", "name": None, "address": {"city": "Beijing"}}}
            ]}


class RegistryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "identities.sqlite3"
        self.cache = Path(tmp.name) / "cache.sqlite3"
        self.provider = server.Adapter(self.cache, key="example", user_agent=USER_AGENT)

    def imported(self):
        identity.create(self.path, snapshot())
        return identity.Registry(self.path)

    def test_atomic_import_refuses_ambiguous_or_truncated_input(self):
        for invalid in [
            lambda d: d.update(count=1), lambda d: d.update(reserved=6),
            lambda d: d["rows"][0]["data"].update(lon="116.3974701"),
            lambda d: d["rows"][0]["data"].update(osm_id=-8),
            lambda d: d["rows"][0]["data"]["metadata"].update(source_osm_type="node"),
            lambda d: d["rows"][0]["data"]["metadata"].update(version=True),
            lambda d: d["rows"][1].update(osm_id=0),
            lambda d: d["rows"].__setitem__(1, d["rows"][0]),
        ]:
            document = snapshot()
            invalid(document)
            with self.assertRaises((server.AdapterError, ValueError, sqlite3.IntegrityError)):
                identity.create(self.path, document)
            self.assertFalse(self.path.exists())
        with self.assertRaises(sqlite3.OperationalError):
            identity.Registry(self.path)
        self.assertFalse(self.path.exists())

    @patch("adapter.server.upstream", return_value=AMAP)
    def test_reserved_numbers_and_history_survive_backup_and_cache_loss(self, upstream):
        registry = self.imported()
        with self.assertRaises(FileExistsError):
            identity.create(self.path)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(registry.lookup(self.provider, "W17", "")[0]["display_name"], "History")
        upstream.assert_not_called()
        self.assertEqual(registry.reverse(self.provider, LAT, LON, "zh")["osm_id"], -7)
        other = LAT + "000001"
        self.assertEqual(registry.reverse(self.provider, other, LON, "zh")["osm_id"], -101)
        backup = self.path.with_name("backup")
        with registry.connect(readonly=True) as db:
            identity.create(backup, source=db)
        self.cache.unlink()
        restored = identity.Registry(backup)
        provider = server.Adapter(self.cache, "example")
        self.assertEqual(restored.reverse(provider, other, LON, "en")["osm_id"], -101)
        self.assertEqual(restored.reverse(provider, LAT + "000002", LON, "en")["osm_id"], -102)
        self.assertEqual(restored.lookup(provider, "N-7,W17", "")[1]["osm_type"], "way")

    @patch("adapter.server.upstream", return_value=AMAP)
    def test_concurrent_allocation(self, upstream):
        identity.create(self.path)
        registry = identity.Registry(self.path)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            rows = list(pool.map(lambda _: registry.reverse(self.provider, LAT, LON, ""), range(16)))
        self.assertEqual({r["osm_id"] for r in rows}, {-1})
        self.assertEqual(identity.Registry(self.path).counts, {"local": 1, "historical": 0})

    def test_frozen_osm_source_and_verified_batch(self):
        registry = self.imported()
        with patch.object(self.provider, "osm", return_value=OSM):
            first = registry.reverse(self.provider, "48.85837", "2.294481", "en")
        with patch.object(self.provider, "osm", return_value=[OSM]) as osm:
            again = registry.lookup(self.provider, "W17,N-101", "fr")
            self.assertEqual(again[1]["osm_id"], first["osm_id"])
            self.assertEqual(osm.call_args.args[-1], "W123")
        with patch.object(self.provider, "osm", return_value=[]), self.assertRaises(server.AdapterError):
            registry.lookup(self.provider, "N-101", "de")

    def test_failure_does_not_reuse_or_fabricate_ids(self):
        registry = self.imported()
        with patch.object(self.provider, "reverse", side_effect=server.AdapterError(502, "failure")):
            with self.assertRaises(server.AdapterError):
                registry.reverse(self.provider, "39", "116", "")
        self.assertEqual(identity.Registry(self.path).counts["local"], 1)
        with patch.object(self.provider, "lookup") as provider:
            for batch in ("N-7,N-7", "N-7,W2", "W-7", "N0", "N01", "X9", "N-88", "N" + "9" * 19,
                          ",".join("N" + str(i + 1) for i in range(51))):
                with self.assertRaises(server.AdapterError):
                    registry.lookup(self.provider, batch, "en")
            provider.assert_not_called()

    @patch("adapter.server.upstream", return_value=AMAP)
    def test_real_http_queries_mixed_ids_errors_and_privacy(self, upstream):
        registry = self.imported()
        log = io.StringIO()
        with contextlib.redirect_stderr(log), serving(server.Server(("127.0.0.1", 0), self.provider, registry)) as url:
            def get(endpoint, status=200):
                req = urllib.request.Request(url + endpoint, headers={"Accept-Language": "zh-CN"})
                try:
                    result = urllib.request.urlopen(req, timeout=3)
                except urllib.error.HTTPError as exc:
                    result = exc
                with result:
                    self.assertEqual(result.status, status)
                    body = json.load(result)
                    if status != 200:
                        self.assertNotIn(LAT, json.dumps(body))
                    return body

            opts = "&addressdetails=1&extratags=1&namedetails=1&zoom=19&format=jsonv2"
            self.assertTrue(get("/health")["nominatim"])
            row = get("/reverse?lat=" + LAT + "&lon=" + LON + opts)
            self.assertEqual(row["osm_id"], -7)
            self.assertEqual(upstream.call_args.args[4], "zh-cn")
            self.assertEqual([r["osm_id"] for r in get("/lookup?osm_ids=W17%2CN-7" + opts)], [17, -7])
            self.assertEqual(get("/lookup?osm_ids="), [])
            for query in ("/reverse", "/reverse?lat=1&lat=2&lon=4", "/reverse?lat=NaN&lon=4",
                          "/lookup?osm_ids=bad", "/lookup", "/lookup?osm_ids=N-7&format=html"):
                get(query, 400)
            get("/lookup?osm_ids=N-404", 409)
            self.path.unlink()
            get("/health", 503)
            get("/reverse?lat=" + LAT + "&lon=" + LON, 503)
            self.assertFalse(self.path.exists())
        self.assertNotIn(LAT, log.getvalue())
