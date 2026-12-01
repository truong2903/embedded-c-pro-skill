#!/usr/bin/env python3
"""Local zero-dependency BM25 search engine for embedded-c-pro-skill datasets."""

import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"

DOMAIN_CONFIG: Dict[str, Dict[str, Any]] = {
    "mcu": {
        "file": "mcu_specs.csv",
        "description": "Datasheet specs, memory limits, interfaces, and silicon pitfalls for 18 MCUs.",
        "id_field": "mcu_id",
        "weights": {
            "mcu_id": 4,
            "family": 3,
            "architecture": 2,
            "keywords": 3,
            "key_pitfalls": 2,
        },
    },
    "patterns": {
        "file": "embedded_patterns.csv",
        "description": "18 deterministic embedded C/C++ architecture and peripheral patterns.",
        "id_field": "pattern_id",
        "weights": {
            "pattern_id": 4,
            "name": 3,
            "category": 2,
            "keywords": 3,
            "problem": 2,
            "solution": 2,
        },
    },
    "misra": {
        "file": "misra_rules.csv",
        "description": "18 MISRA-C:2012, CERT-C, and embedded real-time safety rules.",
        "id_field": "rule_id",
        "weights": {
            "rule_id": 4,
            "linter_id": 4,
            "title": 3,
            "standard": 2,
            "keywords": 3,
            "rationale": 2,
        },
    },
}

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "how",
    "in",
    "into",
    "is",
    "it",
    "not",
    "of",
    "on",
    "or",
    "shall",
    "should",
    "that",
    "the",
    "this",
    "to",
    "use",
    "used",
    "using",
    "when",
    "with",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*")
_SPLIT_RE = re.compile(r"[-_.]+")
_NORM_RE = re.compile(r"[^a-z0-9]+")

_MCU_HINTS = {
    "adc2",
    "architecture",
    "atmega",
    "atmega2560",
    "atmega328p",
    "attiny",
    "attiny85",
    "avr",
    "bluepill",
    "ccm",
    "clock",
    "cortex",
    "datasheet",
    "dtcm",
    "easydma",
    "errata",
    "esp32",
    "esp8266",
    "family",
    "flash",
    "fram",
    "hazard3",
    "icache",
    "iram",
    "locklpm5",
    "mcu",
    "msp430",
    "nrf52",
    "nrf52840",
    "nrf53",
    "nrf5340",
    "pico",
    "pitfall",
    "pitfalls",
    "progmem",
    "psram",
    "rp2040",
    "rp2350",
    "softdevice",
    "specs",
    "sram",
    "stm32",
    "stm32f1",
    "stm32f4",
    "stm32g4",
    "stm32h7",
    "stm32l4",
    "toolchain",
    "voltage",
}

_MISRA_HINTS = {
    "cert",
    "cert-c",
    "compliance",
    "compliant",
    "dir",
    "emb",
    "forbidden",
    "goto",
    "linter",
    "malloc",
    "misra",
    "misra-c",
    "non-compliant",
    "recursion",
    "rule",
    "sprintf",
    "standard",
    "strcpy",
    "str31",
    "violation",
}

_PATTERN_HINTS = {
    "atomic",
    "bootloader",
    "brown-out",
    "circular",
    "cobs",
    "concurrency",
    "crc",
    "critical-section",
    "debounce",
    "deferred",
    "double-buffer",
    "fixed-point",
    "freertos",
    "fsm",
    "heartbeat",
    "idiom",
    "lock-free",
    "memory-pool",
    "mmio",
    "non-blocking",
    "pat",
    "pattern",
    "patterns",
    "ping-pong",
    "q15",
    "q31",
    "ring",
    "rollover",
    "spsc",
    "state-machine",
    "watchdog",
    "wfi",
    "wrap-around",
}


def tokenize(text: str) -> List[str]:
    """Tokenize text into normalized lowercase terms plus compound sub-tokens."""
    if not text:
        return []
    tokens: List[str] = []
    lowered = text.lower()
    for match in _TOKEN_RE.finditer(lowered):
        raw = match.group(0)
        if len(raw) >= 2 and raw not in STOPWORDS:
            tokens.append(raw)
        if any(sep in raw for sep in ("-", "_", ".")):
            for part in _SPLIT_RE.split(raw):
                if len(part) >= 2 and part not in STOPWORDS and part != raw:
                    tokens.append(part)
    return tokens


def _normalize_id(value: str) -> str:
    """Normalize identifiers for exact ID matching regardless of punctuation."""
    return _NORM_RE.sub("", value.lower())


class BM25Index:
    """Pure-Python Okapi BM25 index with field weighting and exact-ID boost."""

    def __init__(
        self,
        records: List[Dict[str, str]],
        domain: str,
        id_field: str,
        field_weights: Dict[str, int],
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.records = records
        self.domain = domain
        self.id_field = id_field
        self.field_weights = field_weights
        self.k1 = k1
        self.b = b

        self.doc_term_freqs: List[Counter] = []
        self.doc_lengths: List[int] = []
        self.doc_freqs: Counter = Counter()
        self.total_docs = len(records)

        for row in records:
            tf: Counter = Counter()
            for field, val in row.items():
                if not val:
                    continue
                weight = self.field_weights.get(field, 1)
                field_tokens = tokenize(val)
                for tok in field_tokens:
                    tf[tok] += weight
            self.doc_term_freqs.append(tf)
            doc_len = sum(tf.values())
            self.doc_lengths.append(doc_len)
            for term in tf.keys():
                self.doc_freqs[term] += 1

        self.avg_dl = (
            sum(self.doc_lengths) / float(self.total_docs)
            if self.total_docs > 0
            else 1.0
        )

    def _idf(self, term: str) -> float:
        """Compute non-negative Lucene-style BM25 IDF."""
        df = self.doc_freqs.get(term, 0)
        if df == 0 or self.total_docs == 0:
            return 0.0
        return math.log(1.0 + (self.total_docs - df + 0.5) / (df + 0.5))

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """Score all records against query and return top_k ranked results."""
        query_tokens = tokenize(query)
        if not query_tokens or self.total_docs == 0:
            return []

        unique_q_tokens = list(dict.fromkeys(query_tokens))
        norm_query = _normalize_id(query)
        norm_q_tokens = {_normalize_id(t) for t in unique_q_tokens}

        scored: List[Tuple[float, Dict[str, str]]] = []
        for idx, row in enumerate(self.records):
            tf_map = self.doc_term_freqs[idx]
            dl = self.doc_lengths[idx]
            if dl == 0:
                continue

            score = 0.0
            for term in unique_q_tokens:
                freq = tf_map.get(term, 0)
                if freq <= 0:
                    continue
                idf = self._idf(term)
                denom = freq + self.k1 * (1.0 - self.b + self.b * (dl / self.avg_dl))
                score += idf * ((freq * (self.k1 + 1.0)) / denom)

            if score <= 0.0:
                continue

            primary_id = row.get(self.id_field, "")
            norm_primary = _normalize_id(primary_id)
            linter_id = row.get("linter_id", "")
            norm_linter = _normalize_id(linter_id) if linter_id and linter_id != "N/A" else ""

            if norm_primary and (
                norm_primary == norm_query
                or norm_primary in norm_q_tokens
                or (len(norm_primary) >= 4 and norm_primary in norm_query)
            ):
                score += 2.0
            elif norm_linter and (
                norm_linter == norm_query or norm_linter in norm_q_tokens
            ):
                score += 2.0

            scored.append((score, row))

        scored.sort(key=lambda item: (-item[0], item[1].get(self.id_field, "")))
        results: List[Dict[str, Any]] = []
        for score, row in scored[:top_k]:
            results.append(
                {
                    "domain": self.domain,
                    "id": row.get(self.id_field, ""),
                    "score": round(score, 4),
                    "record": dict(row),
                }
            )
        return results


def load_domain_records(domain: str, data_dir: Optional[Path] = None) -> List[Dict[str, str]]:
    """Load CSV records for a specific knowledge-base domain using UTF-8."""
    if domain not in DOMAIN_CONFIG:
        raise ValueError(f"Unknown domain: {domain}")
    base_dir = data_dir if data_dir is not None else DEFAULT_DATA_DIR
    csv_path = base_dir / DOMAIN_CONFIG[domain]["file"]
    if not csv_path.is_file():
        raise FileNotFoundError(f"Knowledge base file not found: {csv_path}")
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows: List[Dict[str, str]] = []
        for row in reader:
            cleaned = {k: (v if v is not None else "") for k, v in row.items() if k is not None}
            rows.append(cleaned)
        return rows


def detect_domain(query: str) -> str:
    """Heuristically route a query to mcu, patterns, misra, or all."""
    tokens = set(tokenize(query))
    lowered = query.lower()

    mcu_hits = 0
    misra_hits = 0
    pattern_hits = 0

    for tok in tokens:
        if tok in _MCU_HINTS or tok.startswith(("stm32", "esp32", "esp8266", "atmega", "attiny", "nrf5", "msp430", "rp20", "rp23")):
            mcu_hits += 1
        if tok in _MISRA_HINTS or tok.startswith(("emb-", "misra", "cert")):
            misra_hits += 1
        if tok in _PATTERN_HINTS or tok.startswith("pat-"):
            pattern_hits += 1

    if "misra" in lowered or "cert-c" in lowered or re.search(r"\bemb-\d{3}\b", lowered):
        misra_hits += 2
    if re.search(r"\bpat-\d{3}\b", lowered):
        pattern_hits += 2

    matched_domains = []
    if mcu_hits > 0:
        matched_domains.append(("mcu", mcu_hits))
    if misra_hits > 0:
        matched_domains.append(("misra", misra_hits))
    if pattern_hits > 0:
        matched_domains.append(("patterns", pattern_hits))

    if len(matched_domains) == 1:
        return matched_domains[0][0]
    if len(matched_domains) > 1:
        # If one domain strongly dominates (e.g., explicit rule or MCU ID without cross-domain overlap)
        matched_domains.sort(key=lambda x: -x[1])
        if matched_domains[0][1] >= matched_domains[1][1] + 2:
            return matched_domains[0][0]
        return "all"
    return "all"


def search_knowledge_base(
    query: str,
    domain: str = "auto",
    top_k: int = 5,
    data_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Search one or all knowledge-base domains and return ranked results."""
    valid_domains = set(DOMAIN_CONFIG.keys()) | {"auto", "all"}
    if domain not in valid_domains:
        raise ValueError(f"Unsupported domain '{domain}'. Valid: {sorted(valid_domains)}")
    if top_k < 1:
        raise ValueError("top_k must be >= 1")

    resolved_domain = detect_domain(query) if domain == "auto" else domain
    target_domains = (
        list(DOMAIN_CONFIG.keys()) if resolved_domain == "all" else [resolved_domain]
    )

    def _run_domains(domains_to_search: List[str]) -> List[Dict[str, Any]]:
        combined: List[Dict[str, Any]] = []
        for dom in domains_to_search:
            cfg = DOMAIN_CONFIG[dom]
            records = load_domain_records(dom, data_dir=data_dir)
            index = BM25Index(
                records=records,
                domain=dom,
                id_field=cfg["id_field"],
                field_weights=cfg["weights"],
            )
            combined.extend(index.search(query, top_k=top_k))
        combined.sort(key=lambda item: (-item["score"], item["id"]))
        return combined[:top_k]

    results = _run_domains(target_domains)
    fallback_used = False
    if not results and domain == "auto" and resolved_domain != "all":
        resolved_domain = "all"
        results = _run_domains(list(DOMAIN_CONFIG.keys()))
        fallback_used = True

    return {
        "query": query,
        "requested_domain": domain,
        "resolved_domain": resolved_domain,
        "fallback_to_all": fallback_used,
        "count": len(results),
        "results": results,
    }


def format_results_markdown(payload: Dict[str, Any]) -> str:
    """Format search results in clean ASCII-safe Markdown for agents and humans."""
    lines: List[str] = [
        f"## Knowledge Base Search: `{payload['query']}`",
        f"- Domain: `{payload['resolved_domain']}` (requested: `{payload['requested_domain']}`)",
        f"- Matches: {payload['count']}",
        "",
    ]

    if not payload["results"]:
        lines.append("No matching records found. Try broadening keywords or passing `--domain all`.")
        return "\n".join(lines)

    for idx, hit in enumerate(payload["results"], start=1):
        dom = hit["domain"]
        rec = hit["record"]
        lines.append(f"### {idx}. [{dom.upper()}] {hit['id']} (score: {hit['score']})")
        if dom == "mcu":
            lines.append(
                f"- **Family / Arch:** {rec.get('family', '')} | {rec.get('architecture', '')}"
            )
            lines.append(
                f"- **Resources:** {rec.get('clock_mhz', '')} MHz | "
                f"Flash {rec.get('flash_kb', '')} KB | SRAM {rec.get('sram_kb', '')} KB | "
                f"Vdd {rec.get('voltage_v', '')} V | ADC {rec.get('adc_bits', '')}-bit"
            )
            lines.append(f"- **Interfaces:** {rec.get('interfaces', '')}")
            lines.append(f"- **Low Power:** {rec.get('low_power_ua', '')} uA | **Toolchain:** {rec.get('toolchain', '')}")
            lines.append(f"- **Key Pitfalls:** {rec.get('key_pitfalls', '')}")
        elif dom == "patterns":
            lines.append(f"- **Pattern:** {rec.get('name', '')} ({rec.get('category', '')})")
            lines.append(f"- **Problem:** {rec.get('problem', '')}")
            lines.append(f"- **Solution:** {rec.get('solution', '')}")
            lines.append(
                f"- **Complexity / Footprint:** {rec.get('complexity', '')} | {rec.get('memory_footprint', '')}"
            )
            lines.append(f"- **Anti-Pattern:** {rec.get('anti_pattern', '')}")
            lines.append(f"- **C Idiom:** `{rec.get('c_idiom', '')}`")
        elif dom == "misra":
            lines.append(
                f"- **Rule:** {rec.get('title', '')} ({rec.get('standard', '')}, "
                f"Severity: {rec.get('severity', '')}, Linter: {rec.get('linter_id', '')})"
            )
            lines.append(f"- **Rationale:** {rec.get('rationale', '')}")
            lines.append(f"- **Non-Compliant:** `{rec.get('non_compliant_example', '')}`")
            lines.append(f"- **Compliant:** `{rec.get('compliant_example', '')}`")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Search embedded-c-pro-skill local CSV knowledge base with BM25.",
    )
    parser.add_argument(
        "query",
        nargs="?",
        default="",
        help="Search query (e.g., 'STM32H743 DMA cache', 'lock-free ring buffer', 'EMB-001').",
    )
    parser.add_argument(
        "--domain",
        choices=["auto", "mcu", "patterns", "misra", "all"],
        default="auto",
        help="Target knowledge-base domain (default: auto).",
    )
    parser.add_argument(
        "-n",
        "--top-k",
        type=int,
        default=5,
        help="Maximum number of results to return (default: 5).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output structured JSON instead of Markdown.",
    )
    parser.add_argument(
        "--list-domains",
        action="store_true",
        help="List available domains and exit.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Optional override path for the CSV data directory.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.list_domains:
        if args.json:
            print(
                json.dumps(
                    {
                        dom: {
                            "file": cfg["file"],
                            "description": cfg["description"],
                            "id_field": cfg["id_field"],
                        }
                        for dom, cfg in DOMAIN_CONFIG.items()
                    },
                    indent=2,
                )
            )
        else:
            for dom, cfg in DOMAIN_CONFIG.items():
                print(f"- {dom} ({cfg['file']}): {cfg['description']}")
        return 0

    if not args.query.strip():
        parser.error("A non-empty query is required unless --list-domains is specified.")

    payload = search_knowledge_base(
        query=args.query,
        domain=args.domain,
        top_k=args.top_k,
        data_dir=args.data_dir,
    )

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=True))
    else:
        print(format_results_markdown(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
