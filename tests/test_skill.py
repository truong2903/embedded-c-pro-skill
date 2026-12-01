#!/usr/bin/env python3
"""Comprehensive unit and integration test suite for embedded-c-pro-skill."""

import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
DATA_DIR = SKILL_ROOT / "data"
EXAMPLES_DIR = SKILL_ROOT / "examples"

sys.path.insert(0, str(SCRIPTS_DIR))

import firmware_linter as linter  # noqa: E402
import search_kb as kb  # noqa: E402


class TestDatasetIntegrity(unittest.TestCase):
    """Verify CSV schemas, row counts, encoding, and unique primary keys."""

    EXPECTED_SCHEMAS = {
        "mcu_specs.csv": (
            "mcu_id",
            [
                "mcu_id",
                "family",
                "architecture",
                "clock_mhz",
                "flash_kb",
                "sram_kb",
                "voltage_v",
                "adc_bits",
                "interfaces",
                "low_power_ua",
                "toolchain",
                "key_pitfalls",
                "keywords",
            ],
        ),
        "embedded_patterns.csv": (
            "pattern_id",
            [
                "pattern_id",
                "category",
                "name",
                "problem",
                "solution",
                "complexity",
                "memory_footprint",
                "anti_pattern",
                "c_idiom",
                "keywords",
            ],
        ),
        "misra_rules.csv": (
            "rule_id",
            [
                "rule_id",
                "standard",
                "category",
                "severity",
                "title",
                "rationale",
                "non_compliant_example",
                "compliant_example",
                "linter_id",
                "keywords",
            ],
        ),
    }

    def test_csv_files_complete_and_valid(self) -> None:
        for filename, (id_col, expected_cols) in self.EXPECTED_SCHEMAS.items():
            path = DATA_DIR / filename
            self.assertTrue(path.is_file(), f"Missing dataset: {path}")
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(reader.fieldnames, expected_cols)
                rows = list(reader)
            self.assertGreaterEqual(len(rows), 18, f"{filename} should have >= 18 entries")
            seen_ids = set()
            for idx, row in enumerate(rows, start=2):
                self.assertNotIn(None, row, f"Extra CSV columns at {filename}:{idx}")
                for col in expected_cols:
                    self.assertIsNotNone(row[col], f"Missing column '{col}' at {filename}:{idx}")
                    self.assertTrue(
                        row[col].strip(),
                        f"Empty value for '{col}' at {filename}:{idx}",
                    )
                pk = row[id_col]
                self.assertNotIn(pk, seen_ids, f"Duplicate ID '{pk}' in {filename}")
                seen_ids.add(pk)


class TestBM25Search(unittest.TestCase):
    """Verify tokenization, BM25 ranking, domain routing, and CLI JSON output."""

    def test_tokenize_compound_terms(self) -> None:
        tokens = kb.tokenize("ESP32-S3 Rule 21.3 iram_attr")
        self.assertIn("esp32-s3", tokens)
        self.assertIn("esp32", tokens)
        self.assertIn("s3", tokens)
        self.assertIn("21.3", tokens)
        self.assertIn("21", tokens)
        self.assertIn("iram_attr", tokens)
        self.assertIn("iram", tokens)
        self.assertIn("attr", tokens)

    def test_mcu_ranking_stm32h7(self) -> None:
        res = kb.search_knowledge_base("STM32H743 DMA cache", domain="mcu", top_k=3)
        self.assertGreater(res["count"], 0)
        self.assertEqual(res["results"][0]["id"], "STM32H743VI")

    def test_pattern_ranking_ring_buffer(self) -> None:
        res = kb.search_knowledge_base("lock-free ring buffer ISR", domain="patterns", top_k=3)
        self.assertGreater(res["count"], 0)
        self.assertEqual(res["results"][0]["id"], "PAT-003")

    def test_misra_ranking_malloc(self) -> None:
        res = kb.search_knowledge_base("malloc dynamic allocation", domain="misra", top_k=3)
        self.assertGreater(res["count"], 0)
        top_ids = {hit["id"] for hit in res["results"]}
        self.assertTrue(
            "MISRA-C:2012 Dir 4.12" in top_ids or "MISRA-C:2012 Rule 21.3" in top_ids
        )

    def test_auto_domain_detection_and_fallback(self) -> None:
        self.assertEqual(kb.detect_domain("nRF52840 EasyDMA SoftDevice"), "mcu")
        self.assertEqual(kb.detect_domain("MISRA-C Rule 15.6 braces"), "misra")
        self.assertEqual(kb.detect_domain("table-driven FSM debounce"), "patterns")

        # Force a query that misses if restricted, or returns empty cleanly when nonexistent
        empty = kb.search_knowledge_base("zzznonexistenttokenxyz", domain="auto", top_k=3)
        self.assertEqual(empty["count"], 0)
        self.assertEqual(empty["results"], [])

    def test_cli_json_and_list_domains(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "search_kb.py"),
                "lock-free ring buffer ISR",
                "--domain",
                "patterns",
                "--json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["resolved_domain"], "patterns")
        self.assertEqual(data["results"][0]["id"], "PAT-003")

        list_proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "search_kb.py"), "--list-domains", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(list_proc.returncode, 0)
        domains = json.loads(list_proc.stdout)
        self.assertEqual(set(domains.keys()), {"mcu", "patterns", "misra"})


class TestCommentAndStringStripping(unittest.TestCase):
    """Verify exact comment/string stripping while preserving line numbers."""

    def test_preserves_line_numbers_across_crlf_and_comments(self) -> None:
        src = (
            "// malloc(10); delay(100); goto err;\r\n"
            "/* block comment\r\n"
            "   strcpy(a, b);\r\n"
            "   while (1); */\r\n"
            'const char *s = "escaped \\"malloc(20)\\" and delay(5)";\r\n'
            "char q = '\"';\r\n"
            "// continued line comment \\\r\n"
            "free(ptr);\r\n"
            "uint32_t ok = 1U;\r\n"
        )
        stripped = linter.strip_comments_and_strings(src)
        self.assertEqual(stripped.count("\n"), 9)
        self.assertNotIn("malloc", stripped)
        self.assertNotIn("delay", stripped)
        self.assertNotIn("strcpy", stripped)
        self.assertNotIn("free", stripped)
        self.assertIn("uint32_t ok = 1U;", stripped)

        findings = linter.lint_source(src)
        self.assertEqual(findings, [])


class TestFirmwareLinterRules(unittest.TestCase):
    """Positive and negative unit tests for all 12 rules (EMB-001 through EMB-012)."""

    def _rule_ids(self, code: str) -> set:
        return {f.rule_id for f in linter.lint_source(code)}

    def test_emb001_dynamic_allocation(self) -> None:
        self.assertIn("EMB-001", self._rule_ids("void f(void) { void *p = malloc(16U); free(p); }"))
        self.assertIn("EMB-001", self._rule_ids("void f(void) { uint8_t *p = new uint8_t[8]; delete[] p; }"))
        self.assertNotIn("EMB-001", self._rule_ids("static uint8_t buf[16U];"))

    def test_emb002_blocking_delay_outside_isr(self) -> None:
        self.assertIn("EMB-002", self._rule_ids("void loop(void) { HAL_Delay(50U); }"))
        self.assertNotIn("EMB-002", self._rule_ids("void loop(void) { uint32_t x = millis(); }"))

    def test_emb003_isr_forbidden_calls_and_isr_variants(self) -> None:
        # AVR ISR
        avr_isr = "ISR(TIMER1_COMPA_vect) { printf(\"tick\"); }"
        self.assertIn("EMB-003", self._rule_ids(avr_isr))
        # Cortex-M IRQHandler
        cm_isr = "void USART1_IRQHandler(void) { delay(5U); }"
        cm_rules = self._rule_ids(cm_isr)
        self.assertIn("EMB-003", cm_rules)
        self.assertNotIn("EMB-002", cm_rules)  # Escalated to EMB-003 without duplicate EMB-002
        # attachInterrupt handler
        attached = (
            "void on_pin(void) { xQueueSend(q, &v, 0); }\n"
            "void setup(void) { attachInterrupt(digitalPinToInterrupt(2U), on_pin, RISING); }\n"
        )
        self.assertIn("EMB-003", self._rule_ids(attached))
        # FreeRTOS FromISR variant should be allowed
        safe_rtos = "void EXTI0_IRQHandler(void) { xQueueSendFromISR(q, &v, &woken); }"
        self.assertNotIn("EMB-003", self._rule_ids(safe_rtos))

    def test_emb004_dynamic_string_case_sensitive(self) -> None:
        self.assertIn("EMB-004", self._rule_ids("void f(void) { String s = \"a\"; }"))
        self.assertIn("EMB-004", self._rule_ids("void f(void) { std::string s; }"))
        self.assertNotIn("EMB-004", self._rule_ids("#include <string.h>\nstatic char buf[16];"))

    def test_emb005_unbounded_strings_and_stdio(self) -> None:
        self.assertIn("EMB-005", self._rule_ids("void f(char *d, const char *s) { strcpy(d, s); }"))
        self.assertIn("EMB-005", self._rule_ids("void f(char *b) { sprintf(b, \"%u\", 1U); }"))
        self.assertNotIn("EMB-005", self._rule_ids("void f(char *b) { snprintf(b, 16U, \"%u\", 1U); }"))

    def test_emb006_non_volatile_isr_global(self) -> None:
        bad = (
            "static uint32_t g_ticks = 0U;\n"
            "void SysTick_Handler(void) { g_ticks++; }\n"
        )
        self.assertIn("EMB-006", self._rule_ids(bad))
        good = (
            "static volatile uint32_t g_ticks = 0U;\n"
            "void SysTick_Handler(void) { g_ticks = g_ticks + 1U; }\n"
        )
        self.assertNotIn("EMB-006", self._rule_ids(good))

    def test_emb007_busy_wait_without_timeout(self) -> None:
        self.assertIn("EMB-007", self._rule_ids("void f(void) { while (REG_BUSY == 1U); }"))
        self.assertIn("EMB-007", self._rule_ids("void f(void) { while (REG_BUSY == 1U) { } }"))
        # Timeout guarded wait is allowed
        guarded = (
            "void f(uint32_t t0) {\n"
            "  while ((REG_BUSY == 1U) && ((uint32_t)(millis() - t0) < 10U)) {}\n"
            "}\n"
        )
        self.assertNotIn("EMB-007", self._rule_ids(guarded))
        # do { ... } while (...); is not flagged as EMB-007
        do_while = "void f(void) { do { step(); } while (cond); }"
        self.assertNotIn("EMB-007", self._rule_ids(do_while))

    def test_emb008_basic_integer_types(self) -> None:
        self.assertIn("EMB-008", self._rule_ids("unsigned long tick = 0UL;"))
        self.assertNotIn("EMB-008", self._rule_ids("#include <stdint.h>\nint main(void) { uint32_t x = 0U; return 0; }"))

    def test_emb009_unbraced_control_flow(self) -> None:
        self.assertIn("EMB-009", self._rule_ids("void f(bool ok) { if ((ok) && (1U == 1U)) return; }"))
        self.assertIn("EMB-009", self._rule_ids("void f(bool ok) { if (ok) { return; } else return; }"))
        self.assertNotIn("EMB-009", self._rule_ids("void f(bool ok) { if (ok) { return; } else if (!ok) { return; } }"))

    def test_emb010_switch_missing_default_and_nested_switch(self) -> None:
        outer_missing = (
            "void f(uint8_t a, uint8_t b) {\n"
            "  switch (a) {\n"
            "    case 0U:\n"
            "      switch (b) { default: break; }\n"
            "      break;\n"
            "  }\n"
            "}\n"
        )
        self.assertIn("EMB-010", self._rule_ids(outer_missing))
        both_have_default = (
            "void f(uint8_t a, uint8_t b) {\n"
            "  switch (a) {\n"
            "    case 0U: switch (b) { default: break; } break;\n"
            "    default: break;\n"
            "  }\n"
            "}\n"
        )
        self.assertNotIn("EMB-010", self._rule_ids(both_have_default))

    def test_emb011_goto(self) -> None:
        self.assertIn("EMB-011", self._rule_ids("void f(void) { goto err; err: return; }"))

    def test_emb012_assignment_in_condition(self) -> None:
        self.assertIn("EMB-012", self._rule_ids("void f(uint8_t x) { if ((x = 1U)) { return; } }"))
        self.assertNotIn("EMB-012", self._rule_ids("void f(uint8_t x) { if ((x == 1U) && (x != 2U)) { return; } }"))


class TestExamplesAndCLI(unittest.TestCase):
    """Integration tests on examples/bad_firmware.ino, examples/good_firmware.ino, and CLI."""

    def test_bad_firmware_triggers_all_rules_and_skips_traps(self) -> None:
        bad_path = EXAMPLES_DIR / "bad_firmware.ino"
        source = bad_path.read_text(encoding="utf-8")
        findings = linter.lint_source(source, filename=str(bad_path))
        found_rules = {f.rule_id for f in findings}
        expected_rules = {f"EMB-{i:03d}" for i in range(1, 13)}
        self.assertEqual(
            found_rules,
            expected_rules,
            f"Missing rules: {sorted(expected_rules - found_rules)}",
        )

        # Ensure zero findings on comment/string trap lines
        lines = source.splitlines()
        trap_lines = {
            idx + 1
            for idx, line in enumerate(lines)
            if "TRAP_LINE_" in line or "TRAP_STRING" in line or "String fake" in line or "switch (x)" in line
        }
        self.assertTrue(trap_lines)
        finding_lines = {f.line for f in findings}
        self.assertEqual(finding_lines & trap_lines, set())

        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "firmware_linter.py"), str(bad_path), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        payload = json.loads(proc.stdout)
        self.assertGreaterEqual(payload["total_findings"], 12)

    def test_good_firmware_passes_cleanly(self) -> None:
        good_path = EXAMPLES_DIR / "good_firmware.ino"
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "firmware_linter.py"), str(good_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS:", proc.stdout)

    def test_cli_severity_and_ignore_filters(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            sample = Path(tmpdir) / "sample.c"
            sample.write_text(
                "int g_x = 0;\nvoid f(void) { if (g_x == 0) g_x = 1; }\n",
                encoding="utf-8",
            )
            # Only MEDIUM rules present (EMB-008, EMB-009) -> --severity HIGH passes 0
            high_proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "firmware_linter.py"),
                    str(sample),
                    "--severity",
                    "HIGH",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(high_proc.returncode, 0, high_proc.stdout)

            # Ignore EMB-008 and EMB-009 -> exits 0
            ignore_proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "firmware_linter.py"),
                    str(sample),
                    "--ignore",
                    "EMB-008,EMB-009",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(ignore_proc.returncode, 0, ignore_proc.stdout)

    def test_skill_md_frontmatter(self) -> None:
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill_md.startswith("---\n"))
        self.assertIn("name: embedded-c-pro-skill", skill_md)
        self.assertIn("description:", skill_md)


if __name__ == "__main__":
    unittest.main()
