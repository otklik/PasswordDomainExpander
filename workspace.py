"""In-memory workspace. Rows are replaced, never mutated, so undo shares data."""
import csv
from collections import defaultdict
from dataclasses import dataclass
from core import DEFAULT_HEADERS, parse_origin


@dataclass(frozen=True)
class Format:
    labels: tuple
    keys: tuple
    delimiter: str = ","


@dataclass(eq=False, repr=False)
class Row:
    source: str
    data: dict
    generated: bool = False

    @property
    def origin(self):
        return parse_origin(self.data["url"])

    @property
    def account(self):
        return (self.origin or self.data["url"], self.data["username"])

    @property
    def key(self):
        return (*self.account, self.data["password"])

    @property
    def valid(self):
        return bool(self.data["password"] and (self.origin or self.data["url"].startswith("android://")))


def read_table(stream, source):
    line = stream.readline().lstrip("\ufeff")
    delimiter = max(",;\t", key=line.count)
    labels = tuple(next(csv.reader([line], delimiter=delimiter, strict=True)))
    aliases = {"login": "username", "website": "url", "notes": "note",
               "логин": "username", "пароль": "password", "сайт": "url"}
    keys = tuple(aliases.get(k.strip().lower(), k.strip().lower()) for k in labels)
    if not {"url", "username", "password"} <= set(keys) or len(set(keys)) != len(keys) or "" in keys:
        raise ValueError
    rows = []
    for values in csv.reader(stream, delimiter=delimiter, strict=True):
        if not values:
            continue
        if len(values) != len(keys) or any("\0" in v for v in values):
            raise ValueError
        rows.append(Row(source, dict.fromkeys(DEFAULT_HEADERS, "") | dict(zip(keys, values))))
    return Format(labels, keys, delimiter), rows


def master(rows):
    keys = tuple(dict.fromkeys(DEFAULT_HEADERS + [k for r in rows for k in r.data]))
    return Format(keys, keys)


def write_table(stream, rows, fmt):
    writer = csv.writer(stream, delimiter=fmt.delimiter)
    writer.writerow(fmt.labels)
    for row in rows:
        writer.writerow([row.data.get(k, "") for k in fmt.keys])


class Analysis:
    def __init__(self, rows):
        self.groups = defaultdict(list)
        self.sources = defaultdict(set)
        variants = defaultdict(set)
        self.invalid = set()
        for row in rows:
            self.sources[row.key].add(row.source)
            if not row.valid:
                self.invalid.add(row)
                continue
            self.groups[row.key].append(row)
            variants[row.account].add(row.key)
        self.conflicts = {k for k, v in variants.items() if len(v) > 1}
        self.duplicates = set()
        self.extra = set()
        for group in self.groups.values():
            if len(group) > 1:
                self.duplicates.update(group)
                # Preserve differences in paths, names, notes and browser metadata.
                seen = set()
                for row in group:
                    signature = frozenset((k, v) for k, v in row.data.items() if v)
                    if signature in seen:
                        self.extra.add(row)
                    seen.add(signature)


def additions(rows, rules):
    graph = defaultdict(set)
    for rule in rules:
        if rule.enabled:
            domains = rule.normalized_domains()
            for domain in domains:
                graph[domain].update(domains)
    components = {}
    for domain in graph:
        if domain in components:
            continue
        component = set()
        queue = [domain]
        while queue:
            node = queue.pop()
            if node not in component:
                component.add(node)
                queue.extend(graph[node] - component)
        for node in component:
            components[node] = component
    seen = {r.key for r in rows}
    for row in rows:
        if not row.valid:
            continue
        for target in sorted(components.get(row.origin, ())):
            candidate = Row(row.source, row.data | {"url": target}, generated=True)
            if candidate.key not in seen:
                seen.add(candidate.key)
                yield candidate
