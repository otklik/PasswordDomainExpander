"""Read the bundled Apple catalog and propose changes using exact HTTPS origins."""

from collections import defaultdict
from dataclasses import dataclass
import json
import re

from workspace import Row

_HOST_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_HOSTNAME = re.compile(rf"(?:{_HOST_LABEL}\.)+{_HOST_LABEL}", re.ASCII)


@dataclass(frozen=True)
class AppleCatalog:
    revision: str
    groups: tuple[tuple[str, ...], ...]

    @classmethod
    def load(cls, path):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid catalog")
        revision, groups = data.get("revision"), data.get("shared")
        if not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision):
            raise ValueError("Invalid catalog revision")
        if not isinstance(groups, list):
            raise ValueError("Invalid catalog groups")
        validated = []
        for group in groups:
            if not isinstance(group, list) or not all(
                isinstance(host, str) and len(host) <= 253 and _HOSTNAME.fullmatch(host)
                for host in group
            ) or len(set(group)) < 2:
                raise ValueError("Invalid catalog group")
            validated.append(tuple(sorted({"https://" + host for host in group})))
        return cls(revision, tuple(dict.fromkeys(validated)))


@dataclass(frozen=True)
class Suggestion:
    group: tuple[str, ...]
    sources: tuple[str, ...]
    copies: tuple[Row, ...]
    conflicts: int


def suggestions(catalog, rows, imported_sources, *, include_complete=False):
    originals = defaultdict(list)
    existing = set()
    passwords = defaultdict(set)
    for row in rows:
        origin, login, password = row.key
        existing.add((origin, login, password))
        passwords[(origin, login)].add(password)
        if not row.generated and row.source in imported_sources and password:
            originals[origin].append(row)

    for group in catalog.groups:
        sources = tuple(origin for origin in group if origin in originals)
        proposed = set()
        copies = []
        new_passwords = defaultdict(set)
        for source in sources:
            for row in originals[source]:
                for target in group:
                    # Even overlapping groups remain independent.
                    key = (target, row.data["username"], row.data["password"])
                    if key in existing or key in proposed:
                        continue
                    proposed.add(key)
                    new_passwords[key[:2]].add(key[2])
                    copies.append(Row(row.source, row.data | {"url": target}, generated=True))
        if copies or include_complete:
            conflicts = sum(len(values | passwords[account]) > 1 for account, values in new_passwords.items())
            yield Suggestion(group, sources, tuple(copies), conflicts)
