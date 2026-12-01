#!/usr/bin/env python3
"""Zero-dependency static firmware linter for embedded C/C++ and Arduino (.ino) files."""

import argparse
import bisect
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sys
from typing import Dict, List, Optional, Sequence, Set, Tuple


SUPPORTED_EXTENSIONS = {".c", ".h", ".cpp", ".hpp", ".cc", ".hh", ".ino", ".pde"}

SEVERITY_ORDER: Dict[str, int] = {
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}

RULE_METADATA: Dict[str, Tuple[str, str, str]] = {
    "EMB-001": ("CRITICAL", "MISRA-C:2012 Dir 4.12 / Rule 21.3", "Avoid dynamic heap allocation in firmware"),
    "EMB-002": ("HIGH", "EMB-STD-001", "Avoid blocking delay calls in main/task loops"),
    "EMB-003": ("CRITICAL", "EMB-STD-002", "Forbidden blocking, logging, heap, or non-ISR API inside ISR"),
    "EMB-004": ("HIGH", "EMB-STD-003", "Avoid heap-backed String / std::string classes"),
    "EMB-005": ("CRITICAL", "CERT-C STR31-C / MISRA-C:2012 Rule 21.6", "Avoid unbounded string or unsafe stdio functions"),
    "EMB-006": ("HIGH", "EMB-STD-004", "Global variable modified inside ISR lacks volatile/_Atomic"),
    "EMB-007": ("HIGH", "EMB-STD-005", "Busy-wait loop lacks bounded timeout"),
    "EMB-008": ("MEDIUM", "MISRA-C:2012 Dir 4.6", "Use fixed-width <stdint.h> types instead of basic int/short/long"),
    "EMB-009": ("MEDIUM", "MISRA-C:2012 Rule 15.6", "Control statement body must be enclosed in braces { }"),
    "EMB-010": ("MEDIUM", "MISRA-C:2012 Rule 16.4", "switch statement must include a top-level default: branch"),
    "EMB-011": ("MEDIUM", "MISRA-C:2012 Rule 15.1", "Avoid goto statements"),
    "EMB-012": ("HIGH", "MISRA-C:2012 Rule 14.4", "Assignment '=' inside if/while controlling expression"),
}


@dataclass(frozen=True)
class Finding:
    """Represents a single static analysis finding."""

    rule_id: str
    severity: str
    misra_ref: str
    file: str
    line: int
    column: int
    message: str
    snippet: str
    suggestion: str


@dataclass(frozen=True)
class ISRSpan:
    """Character and line span of an Interrupt Service Routine body."""

    name: str
    start_offset: int
    end_offset: int
    start_line: int
    end_line: int


def normalize_newlines(source: str) -> str:
    """Normalize CRLF and CR line endings to LF."""
    return source.replace("\r\n", "\n").replace("\r", "\n")


def strip_comments_and_strings(source: str) -> str:
    """Strip C/C++ comments and string/char literal interiors while preserving exact line numbers.

    Comments (//, /* ... */) and the interior characters of string ("...") and char ('...')
    literals are replaced with spaces, keeping every newline '\\n' intact so line and column
    offsets match the normalized source 1:1.
    """
    text = normalize_newlines(source)
    n = len(text)
    out: List[str] = []
    i = 0

    NORMAL = 0
    LINE_COMMENT = 1
    BLOCK_COMMENT = 2
    STRING_LITERAL = 3
    CHAR_LITERAL = 4

    state = NORMAL
    while i < n:
        ch = text[i]
        if state == NORMAL:
            if ch == "/" and i + 1 < n and text[i + 1] == "/":
                out.append("  ")
                i += 2
                state = LINE_COMMENT
            elif ch == "/" and i + 1 < n and text[i + 1] == "*":
                out.append("  ")
                i += 2
                state = BLOCK_COMMENT
            elif ch == '"':
                out.append('"')
                i += 1
                state = STRING_LITERAL
            elif ch == "'":
                out.append("'")
                i += 1
                state = CHAR_LITERAL
            else:
                out.append(ch)
                i += 1
        elif state == LINE_COMMENT:
            if ch == "\\" and i + 1 < n and text[i + 1] == "\n":
                out.append(" \n")
                i += 2
            elif ch == "\n":
                out.append("\n")
                i += 1
                state = NORMAL
            else:
                out.append(" ")
                i += 1
        elif state == BLOCK_COMMENT:
            if ch == "*" and i + 1 < n and text[i + 1] == "/":
                out.append("  ")
                i += 2
                state = NORMAL
            elif ch == "\n":
                out.append("\n")
                i += 1
            else:
                out.append(" ")
                i += 1
        elif state == STRING_LITERAL:
            if ch == "\\":
                if i + 1 < n:
                    if text[i + 1] == "\n":
                        out.append(" \n")
                    else:
                        out.append("  ")
                    i += 2
                else:
                    out.append(" ")
                    i += 1
            elif ch == '"':
                out.append('"')
                i += 1
                state = NORMAL
            elif ch == "\n":
                out.append("\n")
                i += 1
                state = NORMAL
            else:
                out.append(" ")
                i += 1
        elif state == CHAR_LITERAL:
            if ch == "\\":
                if i + 1 < n:
                    if text[i + 1] == "\n":
                        out.append(" \n")
                    else:
                        out.append("  ")
                    i += 2
                else:
                    out.append(" ")
                    i += 1
            elif ch == "'":
                out.append("'")
                i += 1
                state = NORMAL
            elif ch == "\n":
                out.append("\n")
                i += 1
                state = NORMAL
            else:
                out.append(" ")
                i += 1

    return "".join(out)


def _build_line_starts(text: str) -> List[int]:
    """Compute character offset of the start of each 0-indexed line."""
    starts = [0]
    for idx, ch in enumerate(text):
        if ch == "\n":
            starts.append(idx + 1)
    return starts


def _offset_to_line_col(line_starts: List[int], offset: int) -> Tuple[int, int]:
    """Convert 0-based character offset to 1-based (line, column)."""
    line_idx = bisect.bisect_right(line_starts, offset) - 1
    if line_idx < 0:
        line_idx = 0
    col = (offset - line_starts[line_idx]) + 1
    return line_idx + 1, col


def _preprocessor_line_numbers(stripped: str) -> Set[int]:
    """Return 1-based line numbers belonging to preprocessor directives (including continuations)."""
    lines = stripped.split("\n")
    pp_lines: Set[int] = set()
    in_continuation = False
    for idx, line in enumerate(lines, start=1):
        s = line.lstrip()
        if in_continuation or s.startswith("#"):
            pp_lines.add(idx)
            in_continuation = line.rstrip().endswith("\\")
        else:
            in_continuation = False
    return pp_lines


def _find_matching_delim(text: str, open_idx: int, open_ch: str, close_ch: str) -> Optional[int]:
    """Find matching closing delimiter starting from open_idx."""
    depth = 0
    n = len(text)
    for idx in range(open_idx, n):
        ch = text[idx]
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return idx
    return None


def _split_top_level_args(arg_str: str) -> List[str]:
    """Split a function argument string on top-level commas only."""
    args: List[str] = []
    depth = 0
    start = 0
    for idx, ch in enumerate(arg_str):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth > 0:
                depth -= 1
        elif ch == "," and depth == 0:
            args.append(arg_str[start:idx].strip())
            start = idx + 1
    tail = arg_str[start:].strip()
    if tail:
        args.append(tail)
    return args


def _compute_brace_depths(text: str) -> List[int]:
    """Return brace nesting depth before each character offset."""
    depths: List[int] = [0] * len(text)
    depth = 0
    for idx, ch in enumerate(text):
        depths[idx] = depth
        if ch == "{":
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
            depths[idx] = depth
    return depths


def _extract_attached_isr_names(stripped: str) -> Set[str]:
    """Collect handler function names passed to attachInterrupt()."""
    names: Set[str] = set()
    for match in re.finditer(r"\battachInterrupt\s*\(", stripped):
        open_paren = match.end() - 1
        close_paren = _find_matching_delim(stripped, open_paren, "(", ")")
        if close_paren is None:
            continue
        args = _split_top_level_args(stripped[open_paren + 1 : close_paren])
        if len(args) >= 2:
            candidate = args[1].strip()
            if candidate.startswith("&"):
                candidate = candidate[1:].strip()
            if re.fullmatch(r"[A-Za-z_]\w*", candidate):
                names.add(candidate)
    return names


def find_isr_spans(stripped: str, line_starts: Optional[List[int]] = None) -> List[ISRSpan]:
    """Detect ISR function definitions and return their character/line spans."""
    if line_starts is None:
        line_starts = _build_line_starts(stripped)
    depths = _compute_brace_depths(stripped)
    attached_names = _extract_attached_isr_names(stripped)
    pp_lines = _preprocessor_line_numbers(stripped)

    spans: List[ISRSpan] = []
    control_kw = {"if", "for", "while", "switch", "else", "do", "catch", "sizeof", "alignof"}

    func_re = re.compile(r"([A-Za-z_]\w*)\s*\(([^;{}]*)\)\s*(?:const\s*)?\{")
    for match in func_re.finditer(stripped):
        fn_name = match.group(1)
        fn_start = match.start(1)
        if depths[fn_start] != 0:
            continue
        fn_line, _ = _offset_to_line_col(line_starts, fn_start)
        if fn_line in pp_lines:
            continue
        if fn_name in control_kw:
            continue

        open_brace = match.end() - 1
        close_brace = _find_matching_delim(stripped, open_brace, "{", "}")
        if close_brace is None:
            continue

        # Inspect header slice back to the previous statement/block boundary
        boundary = max(
            stripped.rfind(";", 0, fn_start),
            stripped.rfind("{", 0, fn_start),
            stripped.rfind("}", 0, fn_start),
        )
        header = stripped[boundary + 1 : open_brace]

        is_isr = False
        if fn_name in {"ISR", "SIGNAL"}:
            is_isr = True
        elif fn_name.endswith(("_IRQHandler", "_Handler")):
            is_isr = True
        elif re.fullmatch(r"HAL_[A-Za-z0-9_]+Callback", fn_name):
            is_isr = True
        elif fn_name in attached_names:
            is_isr = True
        elif re.search(r"\b(?:IRAM_ATTR|ICACHE_RAM_ATTR)\b", header):
            is_isr = True
        elif re.search(r"__attribute__\s*\(\(\s*interrupt\b", header):
            is_isr = True

        if is_isr:
            start_line, _ = _offset_to_line_col(line_starts, open_brace)
            end_line, _ = _offset_to_line_col(line_starts, close_brace)
            spans.append(
                ISRSpan(
                    name=fn_name,
                    start_offset=open_brace,
                    end_offset=close_brace,
                    start_line=start_line,
                    end_line=end_line,
                )
            )

    return spans


def _enclosing_isr(offset: int, isr_spans: List[ISRSpan]) -> Optional[ISRSpan]:
    """Return the enclosing ISRSpan if offset lies inside an ISR body."""
    for span in isr_spans:
        if span.start_offset <= offset <= span.end_offset:
            return span
    return None


def _is_do_while(stripped: str, while_offset: int) -> bool:
    """Return True if the 'while' keyword at while_offset closes a 'do { ... } while' loop."""
    idx = while_offset - 1
    while idx >= 0 and stripped[idx].isspace():
        idx -= 1
    if idx < 0 or stripped[idx] != "}":
        return False
    # Find matching '{' backwards
    depth = 0
    open_brace: Optional[int] = None
    for j in range(idx, -1, -1):
        ch = stripped[j]
        if ch == "}":
            depth += 1
        elif ch == "{":
            depth -= 1
            if depth == 0:
                open_brace = j
                break
    if open_brace is None:
        return False
    before = stripped[:open_brace].rstrip()
    return bool(re.search(r"\bdo\s*$", before))


def _has_timeout_mechanism(cond_text: str) -> bool:
    """Heuristic check for bounded timeout or retry guard in a busy-wait condition."""
    return bool(
        re.search(
            r"\b(?:millis|micros|HAL_GetTick|xTaskGetTickCount|esp_timer_get_time|"
            r"timeout|retries|retry|attempt|attempts|deadline|elapsed|limit|max_wait)\b",
            cond_text,
            re.IGNORECASE,
        )
    )


def _extract_top_level_globals(
    stripped: str, line_starts: List[int], pp_lines: Set[int]
) -> List[Dict[str, object]]:
    """Extract file-scope variable declarations at brace depth 0."""
    globals_list: List[Dict[str, object]] = []
    n = len(stripped)
    depth = 0
    paren_depth = 0
    stmt_chars: List[str] = []
    stmt_start: Optional[int] = None

    def _flush_statement(end_idx: int) -> None:
        if stmt_start is None:
            return
        raw_stmt = "".join(stmt_chars).strip()
        if not raw_stmt:
            return
        line_no, col_no = _offset_to_line_col(line_starts, stmt_start)
        if line_no in pp_lines:
            return
        # Exclude preprocessor fragments, typedefs, externs, using, class/struct/enum definitions
        if re.match(r"^(?:#|typedef\b|extern\b|using\b|namespace\b|template\b|struct\b|union\b|enum\b|class\b)", raw_stmt):
            return
        # Function prototype or object instantiation with constructor parens before '='
        eq_pos = raw_stmt.find("=")
        paren_pos = raw_stmt.find("(")
        if paren_pos != -1 and (eq_pos == -1 or paren_pos < eq_pos):
            return

        # Strip initializer(s) carefully for comma-separated declarators
        is_volatile = bool(re.search(r"\b(?:volatile|_Atomic)\b", raw_stmt))
        is_const = bool(re.search(r"\bconst\b", raw_stmt))
        if is_const:
            return

        parts = _split_top_level_args(raw_stmt)
        for part in parts:
            lhs = part.split("=", 1)[0].strip()
            # Remove trailing array brackets
            lhs_no_arr = re.sub(r"(?:\[[^\]]*\])+\s*$", "", lhs).strip()
            id_match = re.search(r"\b([A-Za-z_]\w*)\s*$", lhs_no_arr)
            if not id_match:
                continue
            var_name = id_match.group(1)
            # Ensure there is a type specifier before var_name on the first declarator
            if part is parts[0]:
                prefix = lhs_no_arr[: id_match.start(1)].strip()
                if not prefix:
                    continue
            globals_list.append(
                {
                    "name": var_name,
                    "is_volatile": is_volatile,
                    "line": line_no,
                    "col": col_no,
                }
            )

    i = 0
    while i < n:
        ch = stripped[i]
        # Skip preprocessor lines completely when collecting statements
        if depth == 0 and paren_depth == 0:
            line_no, _ = _offset_to_line_col(line_starts, i)
            if line_no in pp_lines:
                nl = stripped.find("\n", i)
                i = n if nl == -1 else nl + 1
                stmt_chars.clear()
                stmt_start = None
                continue

        if ch == "{":
            if depth == 0 and paren_depth == 0 and stmt_chars:
                # Entering function body or aggregate initializer
                stmt_text = "".join(stmt_chars)
                if "=" in stmt_text:
                    # Aggregate initializer; keep stmt_chars for flush at ';'
                    pass
                else:
                    # Function body or struct block: discard header
                    stmt_chars.clear()
                    stmt_start = None
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
            if depth == 0:
                # End of function body or struct; reset unless it was an initializer waiting for ';'
                if not stmt_chars:
                    stmt_start = None
        elif depth == 0:
            if ch == "(":
                paren_depth += 1
            elif ch == ")" and paren_depth > 0:
                paren_depth -= 1

            if ch == ";" and paren_depth == 0:
                _flush_statement(i)
                stmt_chars.clear()
                stmt_start = None
            else:
                if stmt_start is None and not ch.isspace():
                    stmt_start = i
                if stmt_start is not None:
                    stmt_chars.append(ch)
        i += 1

    return globals_list


def _is_written_in_span(var_name: str, span_text: str) -> bool:
    """Check if var_name is assigned or incremented/decremented in span_text."""
    esc = re.escape(var_name)
    patterns = [
        rf"\b{esc}\s*(?:\[[^\]]*\])?\s*(?:[+\-*/%&|^]?=|<<=|>>=)(?!=)",
        rf"(?:\+\+|--)\s*\b{esc}\b",
        rf"\b{esc}\s*(?:\+\+|--)",
    ]
    return any(re.search(pat, span_text) for pat in patterns)


def lint_source(
    source: str,
    filename: str = "<memory>",
    min_severity: str = "LOW",
    ignore_rules: Optional[Set[str]] = None,
) -> List[Finding]:
    """Run all 12 static firmware rules against C/C++/Arduino source text."""
    min_level = SEVERITY_ORDER.get(min_severity.upper(), 1)
    ignored = {r.strip().upper() for r in (ignore_rules or set()) if r.strip()}

    normalized = normalize_newlines(source)
    orig_lines = normalized.split("\n")
    stripped = strip_comments_and_strings(normalized)
    line_starts = _build_line_starts(stripped)
    pp_lines = _preprocessor_line_numbers(stripped)
    isr_spans = find_isr_spans(stripped, line_starts=line_starts)

    findings: List[Finding] = []

    def _add(
        rule_id: str,
        offset: int,
        message: str,
        suggestion: str,
        line_override: Optional[int] = None,
        col_override: Optional[int] = None,
    ) -> None:
        if rule_id in ignored:
            return
        severity, misra_ref, _ = RULE_METADATA[rule_id]
        if SEVERITY_ORDER[severity] < min_level:
            return
        if line_override is not None and col_override is not None:
            line_no, col_no = line_override, col_override
        else:
            line_no, col_no = _offset_to_line_col(line_starts, offset)
        snippet = orig_lines[line_no - 1].strip() if 1 <= line_no <= len(orig_lines) else ""
        findings.append(
            Finding(
                rule_id=rule_id,
                severity=severity,
                misra_ref=misra_ref,
                file=filename,
                line=line_no,
                column=col_no,
                message=message,
                snippet=snippet,
                suggestion=suggestion,
            )
        )

    # EMB-001: Dynamic memory allocation
    emb001_re = re.compile(
        r"\b(?:malloc|calloc|realloc|free|strdup|strndup)\s*\("
        r"|\bnew\b(?=\s*(?:\[|[A-Za-z_]))"
        r"|\bdelete\b(?=\s*(?:\[|[A-Za-z_(]))"
    )
    for m in emb001_re.finditer(stripped):
        line_no, _ = _offset_to_line_col(line_starts, m.start())
        if line_no in pp_lines:
            continue
        token = m.group(0).split("(")[0].strip()
        _add(
            "EMB-001",
            m.start(),
            f"Dynamic heap operation '{token}' detected; heap fragmentation compromises deterministic uptime.",
            "Replace with static fixed-size arrays, a fixed-block memory pool (PAT-004), or an SPSC ring buffer (PAT-003).",
        )

    # EMB-002 & EMB-003 (delays)
    delay_re = re.compile(
        r"\b(delay|delayMicroseconds|HAL_Delay|_delay_ms|_delay_us|sleep|usleep)\s*\("
    )
    for m in delay_re.finditer(stripped):
        line_no, _ = _offset_to_line_col(line_starts, m.start())
        if line_no in pp_lines:
            continue
        fn = m.group(1)
        isr = _enclosing_isr(m.start(), isr_spans)
        if isr is not None:
            _add(
                "EMB-003",
                m.start(),
                f"Blocking delay '{fn}()' called inside ISR '{isr.name}'.",
                "Remove all delays from ISRs; set a volatile flag or push an event and handle timing in the main loop (PAT-001, PAT-002).",
            )
        else:
            _add(
                "EMB-002",
                m.start(),
                f"Blocking delay '{fn}()' stalls CPU execution and delays watchdog/task servicing.",
                "Use wrap-around-safe non-blocking timer polling: (uint32_t)(now - last) >= interval (PAT-002).",
            )

    # EMB-003: Other forbidden calls inside ISRs
    isr_forbidden_re = re.compile(
        r"\bSerial\d*\s*\.\s*(?:print|println|printf|write|flush)\s*\("
        r"|\b(?:printf|fprintf|puts|putchar)\s*\("
        r"|\bESP_LOG[EWIDV]\s*\("
        r"|\b(?:vTaskDelay|vTaskDelayUntil)\s*\("
        r"|\b(?:malloc|calloc|realloc|free)\s*\("
        r"|\b(?:xQueueSend|xQueueSendToBack|xQueueSendToFront|xQueueReceive|xSemaphoreGive|xSemaphoreTake|xTaskNotify|xTaskNotifyGive|xEventGroupSetBits)\s*\("
    )
    for span in isr_spans:
        body = stripped[span.start_offset : span.end_offset + 1]
        for m in isr_forbidden_re.finditer(body):
            abs_off = span.start_offset + m.start()
            line_no, _ = _offset_to_line_col(line_starts, abs_off)
            if line_no in pp_lines:
                continue
            call_name = m.group(0).rstrip("(").strip()
            _add(
                "EMB-003",
                abs_off,
                f"Forbidden non-ISR-safe / blocking call '{call_name}()' inside ISR '{span.name}'.",
                "Defer logging/processing out of the ISR via a volatile flag, SPSC ring buffer (PAT-003), or FreeRTOS *FromISR() API (PAT-017).",
            )

    # EMB-004: Arduino String / std::string
    emb004_re = re.compile(r"(?<![.\w:])(std::string|String)\b")
    for m in emb004_re.finditer(stripped):
        line_no, _ = _offset_to_line_col(line_starts, m.start())
        if line_no in pp_lines:
            continue
        _add(
            "EMB-004",
            m.start(),
            f"Dynamic string class '{m.group(1)}' uses heap reallocations and fragments SRAM.",
            "Use fixed-size char buffers with bounded snprintf() formatting (PAT-016).",
        )

    # EMB-005: Unbounded string / unsafe stdio functions
    emb005_re = re.compile(r"\b(strcpy|strcat|sprintf|vsprintf|gets|scanf|sscanf)\s*\(")
    for m in emb005_re.finditer(stripped):
        line_no, _ = _offset_to_line_col(line_starts, m.start())
        if line_no in pp_lines:
            continue
        fn = m.group(1)
        _add(
            "EMB-005",
            m.start(),
            f"Unbounded or unsafe C library call '{fn}()' risks buffer overflow or non-reentrancy.",
            "Replace with bounded snprintf(buf, sizeof(buf), ...) and explicit NUL termination (PAT-016).",
        )

    # EMB-006: Non-volatile globals modified inside an ISR
    if isr_spans:
        globals_info = _extract_top_level_globals(stripped, line_starts, pp_lines)
        for g in globals_info:
            if g["is_volatile"]:
                continue
            g_name = str(g["name"])
            for span in isr_spans:
                span_body = stripped[span.start_offset : span.end_offset + 1]
                if _is_written_in_span(g_name, span_body):
                    _add(
                        "EMB-006",
                        0,
                        f"Global variable '{g_name}' is modified inside ISR '{span.name}' without 'volatile' or '_Atomic'.",
                        f"Qualify '{g_name}' as 'volatile' (and use atomic critical sections for multi-byte access on 8/16-bit MCUs, PAT-006).",
                        line_override=int(g["line"]),
                        col_override=int(g["col"]),
                    )
                    break

    # EMB-007 & EMB-009 & EMB-012: Control statements (if / for / while / else)
    ctrl_re = re.compile(r"\b(if|for|while)\s*\(")
    for m in ctrl_re.finditer(stripped):
        kw = m.group(1)
        line_no, _ = _offset_to_line_col(line_starts, m.start())
        if line_no in pp_lines:
            continue
        if kw == "while" and _is_do_while(stripped, m.start()):
            continue

        open_paren = m.end() - 1
        close_paren = _find_matching_delim(stripped, open_paren, "(", ")")
        if close_paren is None:
            continue

        cond_text = stripped[open_paren + 1 : close_paren]

        # EMB-012: Assignment '=' inside if() or while() controlling expression
        if kw in {"if", "while"}:
            assign_m = re.search(r"(?<![=!<>+\-*/%&|^])=(?!=)", cond_text)
            if assign_m is not None:
                _add(
                    "EMB-012",
                    open_paren + 1 + assign_m.start(),
                    f"Single '=' assignment inside '{kw}(...)' condition; likely intended '=='.",
                    "Use '==' for comparison, or move assignment outside the condition before testing.",
                )

        # Inspect body immediately after ')'
        j = close_paren + 1
        while j < len(stripped) and stripped[j].isspace():
            j += 1
        if j >= len(stripped):
            continue

        next_ch = stripped[j]
        is_empty_while = False
        if kw == "while":
            if next_ch == ";":
                is_empty_while = True
            elif next_ch == "{":
                close_b = _find_matching_delim(stripped, j, "{", "}")
                if close_b is not None and not stripped[j + 1 : close_b].strip():
                    is_empty_while = True

        if is_empty_while and not _has_timeout_mechanism(cond_text):
            _add(
                "EMB-007",
                m.start(),
                "Empty busy-wait 'while' loop without a bounded timeout can hang firmware permanently.",
                "Add a wrap-around-safe timeout guard (e.g., (uint32_t)(millis() - t0) < TIMEOUT_MS) and failure recovery (PAT-011).",
            )
            continue

        # EMB-009: Unbraced control-flow body (exempt empty while handled by EMB-007)
        if next_ch != "{":
            if kw == "while" and next_ch == ";":
                continue
            _add(
                "EMB-009",
                m.start(),
                f"'{kw}' statement body is not enclosed in braces '{{ ... }}'.",
                "Wrap the controlled statement in curly braces { ... } to prevent dangling-else and macro bugs.",
            )

    # EMB-009 (else without braces, excluding 'else if')
    for m in re.finditer(r"\belse\b", stripped):
        line_no, _ = _offset_to_line_col(line_starts, m.start())
        if line_no in pp_lines:
            continue
        j = m.end()
        while j < len(stripped) and stripped[j].isspace():
            j += 1
        if j >= len(stripped):
            continue
        if stripped[j] == "{":
            continue
        if stripped[j : j + 2] == "if" and (j + 2 >= len(stripped) or not (stripped[j + 2].isalnum() or stripped[j + 2] == "_")):
            continue
        _add(
            "EMB-009",
            m.start(),
            "'else' branch is not enclosed in braces '{ ... }'.",
            "Wrap the 'else' branch in curly braces { ... }.",
        )

    # EMB-008: Basic platform-dependent integer types in declarations
    emb008_re = re.compile(
        r"\b(?:(?:unsigned|signed)\s+(?:long\s+long|long|short|int|char)|long\s+long|long\s+int|short\s+int|int|short|long)\b"
    )
    for m in emb008_re.finditer(stripped):
        line_no, _ = _offset_to_line_col(line_starts, m.start())
        if line_no in pp_lines:
            continue
        # Exempt standard entry point 'int main('
        tail = stripped[m.end() :]
        if m.group(0) == "int" and re.match(r"\s+main\s*\(", tail):
            continue
        # Exempt explicit C-style casts like '(long)x' or '(int)val'
        before = stripped[: m.start()].rstrip()
        after = stripped[m.end() :].lstrip()
        if before.endswith("(") and after.startswith(")"):
            continue
        _add(
            "EMB-008",
            m.start(),
            f"Platform-dependent basic integer type '{m.group(0)}' used instead of fixed-width <stdint.h> type.",
            "Replace with explicit width types such as uint8_t, int16_t, uint32_t, or int32_t.",
        )

    # EMB-010: switch without top-level default:
    for m in re.finditer(r"\bswitch\s*\(", stripped):
        line_no, _ = _offset_to_line_col(line_starts, m.start())
        if line_no in pp_lines:
            continue
        open_paren = m.end() - 1
        close_paren = _find_matching_delim(stripped, open_paren, "(", ")")
        if close_paren is None:
            continue
        j = close_paren + 1
        while j < len(stripped) and stripped[j].isspace():
            j += 1
        if j >= len(stripped) or stripped[j] != "{":
            continue
        close_brace = _find_matching_delim(stripped, j, "{", "}")
        if close_brace is None:
            continue

        # Scan inside { ... } at relative brace depth 0 for 'default:'
        has_top_default = False
        rel_depth = 0
        k = j + 1
        while k < close_brace:
            ch = stripped[k]
            if ch == "{":
                rel_depth += 1
                k += 1
            elif ch == "}":
                if rel_depth > 0:
                    rel_depth -= 1
                k += 1
            elif rel_depth == 0 and stripped[k : k + 7] == "default":
                prev_ok = k == j + 1 or not (stripped[k - 1].isalnum() or stripped[k - 1] == "_")
                if prev_ok and re.match(r"default\s*:", stripped[k:close_brace]):
                    has_top_default = True
                    break
                k += 7
            else:
                k += 1

        if not has_top_default:
            _add(
                "EMB-010",
                m.start(),
                "'switch' statement is missing a top-level 'default:' label.",
                "Add a 'default:' branch to safely handle unexpected states or corrupted enum values (PAT-005).",
            )

    # EMB-011: goto statement
    for m in re.finditer(r"\bgoto\s+[A-Za-z_]\w*\s*;", stripped):
        line_no, _ = _offset_to_line_col(line_starts, m.start())
        if line_no in pp_lines:
            continue
        _add(
            "EMB-011",
            m.start(),
            "'goto' statement breaks structured control flow.",
            "Refactor with early returns, helper functions, or a finite state machine (PAT-005).",
        )

    findings.sort(key=lambda f: (f.file, f.line, f.column, f.rule_id))
    return findings


def collect_target_files(targets: Sequence[Path]) -> List[Path]:
    """Resolve file and directory arguments into a sorted list of source files."""
    files: List[Path] = []
    seen: Set[Path] = set()
    for target in targets:
        if not target.exists():
            raise FileNotFoundError(f"Path does not exist: {target}")
        if target.is_file():
            resolved = target.resolve()
            if resolved not in seen:
                seen.add(resolved)
                files.append(target)
        elif target.is_dir():
            for child in sorted(target.rglob("*")):
                if child.is_file() and child.suffix.lower() in SUPPORTED_EXTENSIONS:
                    resolved = child.resolve()
                    if resolved not in seen:
                        seen.add(resolved)
                        files.append(child)
        else:
            raise ValueError(f"Unsupported path type: {target}")
    return files


def lint_path(
    target: Path,
    min_severity: str = "LOW",
    ignore_rules: Optional[Set[str]] = None,
) -> Tuple[List[Path], List[Finding]]:
    """Lint a single file or recursively lint a directory."""
    files = collect_target_files([target])
    all_findings: List[Finding] = []
    for file_path in files:
        content = file_path.read_text(encoding="utf-8")
        all_findings.extend(
            lint_source(
                content,
                filename=str(file_path),
                min_severity=min_severity,
                ignore_rules=ignore_rules,
            )
        )
    all_findings.sort(key=lambda f: (f.file, f.line, f.column, f.rule_id))
    return files, all_findings


def format_findings_text(files: Sequence[Path], findings: Sequence[Finding]) -> str:
    """Format linter results in concise ASCII-safe human/agent-readable text."""
    counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for f in findings:
        counts[f.severity] = counts.get(f.severity, 0) + 1

    lines: List[str] = [
        f"Firmware Linter Report: {len(files)} file(s) scanned, {len(findings)} finding(s)",
        (
            "Severity summary: "
            f"CRITICAL={counts['CRITICAL']}, HIGH={counts['HIGH']}, "
            f"MEDIUM={counts['MEDIUM']}, LOW={counts['LOW']}"
        ),
    ]
    if not findings:
        lines.append("PASS: No static firmware safety violations detected.")
        return "\n".join(lines)

    lines.append("")
    for f in findings:
        lines.append(
            f"[{f.severity}] {f.rule_id} ({f.misra_ref}) {f.file}:{f.line}:{f.column} - {f.message}"
        )
        if f.snippet:
            lines.append(f"  Code: {f.snippet}")
        lines.append(f"  Fix : {f.suggestion}")
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Static embedded C/C++ and Arduino firmware linter (zero external dependencies).",
    )
    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="File(s) or directory(ies) to scan.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON output.",
    )
    parser.add_argument(
        "--severity",
        choices=["CRITICAL", "HIGH", "MEDIUM", "LOW"],
        default="LOW",
        help="Minimum severity level to report (default: LOW).",
    )
    parser.add_argument(
        "--ignore",
        default="",
        help="Comma-separated list of rule IDs to suppress (e.g., EMB-008,EMB-009).",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    ignore_set = {item.strip().upper() for item in args.ignore.split(",") if item.strip()}
    try:
        files = collect_target_files(args.paths)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if not files:
        print("Error: No supported C/C++/Arduino files found at target path(s).", file=sys.stderr)
        return 2

    all_findings: List[Finding] = []
    for file_path in files:
        try:
            content = file_path.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"Error reading {file_path}: {exc}", file=sys.stderr)
            return 2
        all_findings.extend(
            lint_source(
                content,
                filename=str(file_path),
                min_severity=args.severity,
                ignore_rules=ignore_set,
            )
        )

    all_findings.sort(key=lambda f: (f.file, f.line, f.column, f.rule_id))

    if args.json:
        counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for f in all_findings:
            counts[f.severity] = counts.get(f.severity, 0) + 1
        payload = {
            "files_scanned": [str(p) for p in files],
            "total_findings": len(all_findings),
            "summary_by_severity": counts,
            "findings": [asdict(f) for f in all_findings],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=True))
    else:
        print(format_findings_text(files, all_findings))

    return 1 if all_findings else 0


if __name__ == "__main__":
    sys.exit(main())
