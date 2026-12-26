"""Privacy-first password CSV domain extractor and expander.

Security contract:
- Domain extraction and preview functions NEVER return usernames, passwords, or notes.
- No credentials are ever logged, printed, or written to rule/report files.
- Secret fields are copied strictly in memory during expand_csv() to write the output CSV.
"""

from __future__ import annotations

import csv
import json
import os
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional
from urllib.parse import urlsplit

DEFAULT_HEADERS = ["name", "url", "username", "password", "note"]


def parse_origin(raw_url: str) -> Optional[str]:
    """Return normalized 'scheme://host[:port]' for http(s) URLs, else None.

    Strips path, query parameters, fragments, and any userinfo.
    """
    text = (raw_url or "").strip()
    if not text:
        return None
    try:
        parts = urlsplit(text)
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or not parts.hostname:
        return None
    host = parts.hostname.lower()
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    origin = f"{scheme}://{host}"
    try:
        port = parts.port
    except ValueError:
        return None
    if port is not None:
        default_port = 80 if scheme == "http" else 443
        if port != default_port:
            origin = f"{origin}:{port}"
    return origin


def normalize_domain_input(value: str) -> Optional[str]:
    """Accept 'accounts.google.com' or 'https://accounts.google.com/foo' -> origin."""
    text = (value or "").strip()
    if not text:
        return None
    if "://" not in text:
        text = f"https://{text}"
    return parse_origin(text)


@dataclass
class DomainRule:
    name: str
    domains: list[str]
    enabled: bool = True

    def normalized_domains(self) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for raw in self.domains:
            origin = normalize_domain_input(raw)
            if origin and origin not in seen:
                seen.add(origin)
                result.append(origin)
        return result


@dataclass
class DomainReport:
    total_rows: int
    empty_url_rows: int
    non_http_schemes: dict[str, int]
    origin_counts: dict[str, int]

    @property
    def unique_origins(self) -> int:
        return len(self.origin_counts)


@dataclass
class RuleStat:
    name: str
    matched_rows: int
    added_rows: int
    domains: list[str]


@dataclass
class ExpansionPreview:
    total_input_rows: int
    total_output_rows: int
    added_rows: int
    skipped_duplicates: int
    non_http_rows: int
    empty_url_rows: int
    rule_stats: list[RuleStat] = field(default_factory=list)


@dataclass
class ExpansionResult:
    output_path: str
    total_input_rows: int
    total_output_rows: int
    added_rows: int
    skipped_duplicates: int
    rule_stats: list[RuleStat] = field(default_factory=list)


def load_rules(path: str | Path, fallback_path: Optional[str | Path] = None) -> list[DomainRule]:
    target = Path(path)
    if not target.exists() and fallback_path and Path(fallback_path).exists():
        target = Path(fallback_path)
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    items = raw.get("rules", raw) if isinstance(raw, dict) else raw
    rules: list[DomainRule] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip() or "Без названия"
        enabled = bool(item.get("enabled", True))
        raw_domains = item.get("domains") or []
        rule = DomainRule(name=name, domains=list(raw_domains), enabled=enabled)
        rule.domains = rule.normalized_domains()
        if rule.domains:
            rules.append(rule)
    return rules


def save_rules(path: str | Path, rules: Iterable[DomainRule]) -> None:
    target = Path(path)
    payload = {
        "version": 1,
        "rules": [
            {
                "name": r.name.strip() or "Без названия",
                "enabled": bool(r.enabled),
                "domains": r.normalized_domains(),
            }
            for r in rules
            if r.normalized_domains()
        ],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def _find_url_column(fieldnames: list[str]) -> str:
    for col in fieldnames:
        if col.strip().lower() == "url":
            return col
    raise ValueError("В CSV не найдена колонка 'url'.")


def _find_column(fieldnames: list[str], target_lower: str) -> Optional[str]:
    for col in fieldnames:
        if col.strip().lower() == target_lower:
            return col
    return None


def extract_domains(csv_path: str | Path) -> DomainReport:
    """Read ONLY the 'url' column and return origin counts without any secrets."""
    origin_counts: Counter[str] = Counter()
    non_http: Counter[str] = Counter()
    total = 0
    empty = 0

    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("CSV-файл пуст или не содержит заголовков.")
        url_col = _find_url_column(list(reader.fieldnames))
        for row in reader:
            total += 1
            raw_url = (row.get(url_col) or "").strip()
            if not raw_url:
                empty += 1
                continue
            origin = parse_origin(raw_url)
            if origin:
                origin_counts[origin] += 1
            else:
                scheme = urlsplit(raw_url).scheme.lower() or "no-scheme"
                non_http[scheme] += 1

    return DomainReport(
        total_rows=total,
        empty_url_rows=empty,
        non_http_schemes=dict(non_http),
        origin_counts=dict(sorted(origin_counts.items(), key=lambda x: (-x[1], x[0]))),
    )


def export_domains_txt(csv_path: str | Path, out_path: str | Path) -> int:
    """Export unique 'scheme://host' origins only (safe, no paths/params/secrets)."""
    report = extract_domains(csv_path)
    lines = sorted(report.origin_counts.keys())
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as f:
        for line in lines:
            f.write(line + "\n")
    return len(lines)


def _process_rows(
    csv_path: str | Path,
    rules: list[DomainRule],
    deduplicate: bool = True,
) -> tuple[list[str], list[dict[str, str]], ExpansionPreview]:
    active_rules: list[tuple[DomainRule, list[str], set[str]]] = []
    for r in rules:
        if not r.enabled:
            continue
        doms = r.normalized_domains()
        if len(doms) >= 2:
            active_rules.append((r, doms, set(doms)))

    matched_counter: Counter[int] = Counter()
    added_counter: Counter[int] = Counter()
    seen_keys: set[tuple[str, str, str]] = set()
    output_rows: list[dict[str, str]] = []
    total_input = 0
    skipped_dups = 0
    non_http_rows = 0
    empty_url_rows = 0
    added_rows = 0

    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("CSV-файл пуст или не содержит заголовков.")
        fieldnames = list(reader.fieldnames)
        url_col = _find_url_column(fieldnames)
        user_col = _find_column(fieldnames, "username")
        pass_col = _find_column(fieldnames, "password")

        def make_key(raw_url: str, row_dict: dict[str, str]) -> tuple[str, str, str]:
            norm = parse_origin(raw_url) or raw_url.strip()
            user = (row_dict.get(user_col) or "") if user_col else ""
            pwd = (row_dict.get(pass_col) or "") if pass_col else ""
            return (norm, user, pwd)

        source_rows = list(reader)

    # Pass 1: keep all original rows (optionally deduplicated) and register their keys.
    row_origins: list[Optional[str]] = []
    for src in source_rows:
        total_input += 1
        row = {col: (src.get(col) if src.get(col) is not None else "") for col in fieldnames}
        raw_url = (row.get(url_col) or "").strip()
        origin = parse_origin(raw_url)
        if not raw_url:
            empty_url_rows += 1
        elif not origin:
            non_http_rows += 1
        row_origins.append(origin)

        key = make_key(raw_url, row)
        if deduplicate and key in seen_keys:
            skipped_dups += 1
            continue
        seen_keys.add(key)
        output_rows.append(row)

    # Pass 2: expand rows across matching active rule groups.
    for src, origin in zip(source_rows, row_origins):
        if not origin:
            continue
        base_row = {col: (src.get(col) if src.get(col) is not None else "") for col in fieldnames}
        for idx, (_rule, doms, dom_set) in enumerate(active_rules):
            if origin not in dom_set:
                continue
            matched_counter[idx] += 1
            for target_origin in doms:
                if target_origin == origin:
                    continue
                new_row = dict(base_row)
                new_row[url_col] = target_origin
                key = make_key(target_origin, new_row)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                output_rows.append(new_row)
                added_rows += 1
                added_counter[idx] += 1

    rule_stats = [
        RuleStat(
            name=rule.name,
            matched_rows=matched_counter[idx],
            added_rows=added_counter[idx],
            domains=doms,
        )
        for idx, (rule, doms, _dom_set) in enumerate(active_rules)
    ]

    preview = ExpansionPreview(
        total_input_rows=total_input,
        total_output_rows=len(output_rows),
        added_rows=added_rows,
        skipped_duplicates=skipped_dups,
        non_http_rows=non_http_rows,
        empty_url_rows=empty_url_rows,
        rule_stats=rule_stats,
    )
    return fieldnames, output_rows, preview


def preview_expansion(
    csv_path: str | Path,
    rules: list[DomainRule],
    deduplicate: bool = True,
) -> ExpansionPreview:
    """Return privacy-safe expansion statistics without writing any file."""
    _fieldnames, _rows, preview = _process_rows(csv_path, rules, deduplicate=deduplicate)
    return preview


def expand_csv(
    input_csv: str | Path,
    output_csv: str | Path,
    rules: list[DomainRule],
    deduplicate: bool = True,
) -> ExpansionResult:
    """Write expanded CSV using UTF-8 encoding. Never prints/returns secrets."""
    in_path = Path(input_csv).resolve()
    out_path = Path(output_csv).resolve()
    if in_path == out_path:
        raise ValueError("Выходной файл не должен совпадать с входным.")

    fieldnames, rows, preview = _process_rows(in_path, rules, deduplicate=deduplicate)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return ExpansionResult(
        output_path=str(out_path),
        total_input_rows=preview.total_input_rows,
        total_output_rows=preview.total_output_rows,
        added_rows=preview.added_rows,
        skipped_duplicates=preview.skipped_duplicates,
        rule_stats=preview.rule_stats,
    )


def map_origin_to_rules(rules: list[DomainRule]) -> dict[str, list[str]]:
    """Map each normalized origin to names of rules containing it."""
    mapping: dict[str, list[str]] = {}
    for rule in rules:
        if not rule.enabled:
            continue
        for dom in rule.normalized_domains():
            mapping.setdefault(dom, []).append(rule.name)
    return mapping


def wipe_and_delete_file(file_path: str | Path) -> None:
    """Overwrite file bytes with zeros once, flush, and remove without Recycle Bin.

    Note: on SSDs/NVMe this is best-effort hygiene, not physical sector erasure.
    """
    target = Path(file_path)
    if not target.exists():
        raise FileNotFoundError(f"Файл не найден: {target}")
    size = target.stat().st_size
    with target.open("r+b") as f:
        remaining = size
        chunk = b"\x00" * 65536
        while remaining > 0:
            to_write = min(remaining, len(chunk))
            f.write(chunk[:to_write])
            remaining -= to_write
        f.flush()
        os.fsync(f.fileno())
    target.unlink()
