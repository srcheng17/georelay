"""Permanent Nominatim identities. Only explicit init/import can create a registry."""

import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile

from .model import AdapterError, MAX_ID, MAX_IDS, coordinate, request_address, unique_object


TYPES = {"N": "node", "W": "way", "R": "relation"}
MAX_EXPORT = 128 * 1024 * 1024


def registry_path():
    return Path(os.environ.get("ADAPTER_IDENTITY_DB", "/data/identities.sqlite3"))


def validate(condition):
    if not condition:
        raise ValueError("Invalid address registry or export")


def parse_ids(value):
    if value == "":  # An all-unknown chunk produces an empty osm_ids parameter.
        return []
    items = value.split(",")
    if len(items) > MAX_IDS or len(set(items)) != len(items):
        raise AdapterError(400, "Invalid lookup batch")
    keys = []
    for token in items:
        if not re.fullmatch(r"[NWR]-?[1-9][0-9]{0,18}", token):
            raise AdapterError(400, "Invalid lookup identity")
        number = int(token[1:])
        if abs(number) > MAX_ID or (number < 0 and token[0] != "N"):
            raise AdapterError(400, "Invalid lookup identity")
        keys.append((TYPES[token[0]], number))
    return keys


def point(number, lat, lon, context):
    return request_address({"osm_type": "node", "osm_id": number, "lat": lat,
                            "lon": lon, "context": context})


def provenance(data):
    validate(type(data.get("version")) is int and data["version"] == 1)
    return {k: v for k, v in data.items() if k != "version"}


def load_export(db, document):
    validate(type(document["version"]) is int and document["version"] == 1)
    high = document["reserved"]
    validate(type(high) is int and 0 <= high <= MAX_ID)
    rows = document["rows"]
    validate(isinstance(rows, list) and type(document["count"]) is int and len(rows) == document["count"])
    db.execute("CREATE TABLE allocation (singleton INTEGER PRIMARY KEY CHECK(singleton=1), reserved INTEGER NOT NULL CHECK(reserved>=0))")
    db.execute("INSERT INTO allocation VALUES(1,?)", (high,))
    db.execute("""CREATE TABLE points (
        id INTEGER PRIMARY KEY CHECK(id<0), lat TEXT NOT NULL, lon TEXT NOT NULL,
        context TEXT NOT NULL, UNIQUE(lat,lon))""")
    db.execute("""CREATE TABLE history (
        kind TEXT NOT NULL, id INTEGER NOT NULL CHECK(id>0), body TEXT NOT NULL,
        PRIMARY KEY(kind,id))""")
    for row in rows:
        kind, number, data = row["osm_type"], row["osm_id"], row["data"]
        validate(kind in TYPES.values() and type(number) is int and 0 < abs(number) <= MAX_ID)
        lat, lon = coordinate(row["lat"], 90), coordinate(row["lon"], 180)
        if number < 0:
            validate(kind == "node" and -number <= high and data["osm_type"] == kind
                     and type(data["osm_id"]) is int and data["osm_id"] == number
                     and coordinate(data["lat"], 90) == lat and coordinate(data["lon"], 180) == lon)
            context = provenance(data["metadata"])
            point(number, lat, lon, context)
            db.execute("INSERT INTO points VALUES(?,?,?,?)", (number, lat, lon, json.dumps(context)))
        else:
            # Old positive IDs may be hashes from a fork. Never send them to OSM.
            validate(set(data) == {"display_name", "name", "address"} and isinstance(data["address"], dict)
                     and isinstance(data["display_name"], str) and data["display_name"].strip()
                     and all(v is None or isinstance(v, str) for v in [data["name"], *data["address"].values()]))
            body = dict(data, osm_id=number, osm_type=kind, lat=lat, lon=lon)
            db.execute("INSERT INTO history VALUES(?,?,?)", (kind, number, json.dumps(body)))
    db.execute("PRAGMA user_version=1")


def create(path, document=None, source=None):
    """Publish a complete database without replacing an existing file, even on a race."""
    path = Path(path)
    if path.exists():
        raise FileExistsError
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        stage = Path(temp) / "registry"
        stage.touch(mode=0o600)
        with contextlib.closing(sqlite3.connect(stage)) as db:
            if source is None:
                if document is None:
                    document = {"version": 1, "count": 0, "rows": [], "reserved": 0}
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    load_export(db, document)
            else:
                source.backup(db)
            verify(db)
        os.link(stage, path)


def verify(db):
    validate(db.execute("PRAGMA user_version").fetchone() == (1,))
    validate(db.execute("PRAGMA quick_check").fetchall() == [("ok",)])
    high, = db.execute("SELECT reserved FROM allocation WHERE singleton=1").fetchone()
    count, lowest = db.execute("SELECT count(*), min(id) FROM points").fetchone()
    validate(type(high) is int and (lowest is None or -lowest <= high))
    return {"local": count, "historical": db.execute("SELECT count(*) FROM history").fetchone()[0]}


class Registry:
    def __init__(self, path):
        self.uri = Path(path).resolve().as_uri()
        with self.connect(readonly=True) as db:
            self.counts = verify(db)

    @contextlib.contextmanager
    def connect(self, readonly=False):
        # Never silently reset numbering if the volume disappears.
        mode = "ro" if readonly else "rw"
        with contextlib.closing(sqlite3.connect(self.uri + "?mode=" + mode, uri=True, timeout=2)) as db:
            with db:
                yield db

    def health(self):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT reserved FROM allocation WHERE singleton=1").fetchone() is None:
                raise AdapterError(503, "Identity storage unavailable")

    def reverse(self, adapter, lat, lon, language):
        lat, lon = coordinate(lat, 90), coordinate(lon, 180)
        with self.connect(readonly=True) as db:
            found = db.execute("SELECT id FROM points WHERE lat=? AND lon=?", (lat, lon)).fetchone()
        if found:
            return self.lookup(adapter, "N" + str(found[0]), language)[0]
        # Resolve outside the write lock. An uncommitted placeholder never leaves this process.
        body = adapter.reverse(point(-1, lat, lon, {"outside_mainland": False}), language)
        context = provenance(body["georelay"])
        point(-1, lat, lon, context)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            winner = db.execute("SELECT id, context FROM points WHERE lat=? AND lon=?", (lat, lon)).fetchone()
            if winner is None:
                high, = db.execute("SELECT reserved FROM allocation WHERE singleton=1").fetchone()
                if high >= MAX_ID:
                    raise AdapterError(503, "Identity space exhausted")
                number = -high - 1
                db.execute("UPDATE allocation SET reserved=? WHERE singleton=1", (-number,))
                db.execute("INSERT INTO points VALUES (?,?,?,?)", (number, lat, lon, json.dumps(context)))
            else:
                number, saved = winner
                if json.loads(saved) != context:
                    raise AdapterError(409, "Concurrent source change")
        return dict(body, osm_id=number)

    def lookup(self, adapter, ids, language):
        keys = parse_ids(ids)
        result, points = {}, []
        with self.connect(readonly=True) as db:
            for kind, number in keys:
                if number > 0:
                    old = db.execute("SELECT body FROM history WHERE kind=? AND id=?", (kind, number)).fetchone()
                    if old:
                        result[(kind, number)] = json.loads(old[0])
                        continue
                else:
                    row = db.execute("SELECT lat,lon,context FROM points WHERE id=?", (number,)).fetchone()
                    if row:
                        points.append(point(number, row[0], row[1], json.loads(row[2])))
                        continue
                raise AdapterError(409, "Missing identity mapping")
        if points:
            bodies = adapter.lookup(points, language)
            if len(bodies) != len(points):
                raise AdapterError(502, "Incomplete provider response")
            changes = []
            for request, body in zip(points, bodies):
                old, new = request["context"], provenance(body["georelay"])
                if (point(body["osm_id"], body["lat"], body["lon"], new) != {**request, "context": new}
                        or body["osm_type"] != "node"
                        or any(new.get(k) != v for k, v in old.items() if k != "outside_mainland" or v)):
                    raise AdapterError(502, "Inconsistent provider identity")
                if old != new:
                    changes.append((request["osm_id"], old, new))
                result[("node", request["osm_id"])] = body
            if changes:
                with self.connect() as db:
                    db.execute("BEGIN IMMEDIATE")
                    for number, old, new in changes:
                        current, = db.execute("SELECT context FROM points WHERE id=?", (number,)).fetchone()
                        if json.loads(current) not in (old, new):
                            raise AdapterError(409, "Concurrent source change")
                        db.execute("UPDATE points SET context=? WHERE id=?", (json.dumps(new), number))
        return [result[key] for key in keys]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "import", "audit"):
        commands.add_parser(name)
    commands.add_parser("backup").add_argument("destination", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    path = registry_path()
    if args.action == "init":
        create(path)
    elif args.action == "import":
        raw = sys.stdin.buffer.read(MAX_EXPORT + 1)
        validate(len(raw) <= MAX_EXPORT)
        document = json.loads(raw, object_pairs_hook=unique_object)
        validate(isinstance(document, dict))
        create(path, document)
    registry = Registry(path)
    if args.action == "backup":
        with registry.connect(readonly=True) as source:
            create(args.destination, source=source)
    print(json.dumps(registry.counts))


if __name__ == "__main__":
    try:
        main()
    except FileExistsError:
        sys.exit("Refusing to replace an existing database")
    except Exception:
        sys.exit("Identity operation failed. Check source, permissions and schema.")
