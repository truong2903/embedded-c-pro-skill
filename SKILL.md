---
name: embedded-c-pro-skill
description: >-
  Domain-intelligence skill for deterministic embedded C/C++ and Arduino firmware
  engineering, hardware pitfall lookup, and static safety auditing. Use this skill
  whenever designing, writing, reviewing, porting, or debugging firmware for AVR
  (ATmega328P, ATmega2560, ATtiny85), ESP32/ESP8266 (ESP32, S3, C3, C6), STM32
  (F1, F4, H7, L4, G4), Raspberry Pi Pico (RP2040, RP2350), Nordic nRF (nRF52840,
  nRF5340), or TI MSP430, or when verifying MISRA-C:2012 / CERT-C compliance with
  local BM25 search and the static firmware linter.
---

# Embedded C Pro Skill

Deterministic firmware engineering intelligence backed by a local CSV knowledge base ([data/mcu_specs.csv](./data/mcu_specs.csv), [data/embedded_patterns.csv](./data/embedded_patterns.csv), [data/misra_rules.csv](./data/misra_rules.csv)), a zero-dependency Okapi BM25 search engine ([scripts/search_kb.py](./scripts/search_kb.py)), and a 12-rule comment-aware static firmware linter ([scripts/firmware_linter.py](./scripts/firmware_linter.py)).

## Prerequisites

All bundled scripts use the **Python 3.9+ standard library only** (zero `pip` packages, zero network calls). Verify availability:

```bash
python3 --version || python --version
```

> **Windows Note:** Use `python` instead of `python3` in Windows PowerShell/CMD (for example, `python scripts/search_kb.py ...`). Do not run system package managers (`apt`, `brew`, `winget`, `pip`) on behalf of this skill.

---

## When to Activate & Domain Routing

| User Intent | Action | Target |
| :--- | :--- | :--- |
| Selecting an MCU or checking RAM/Flash/errata/DMA limits | Query `--domain mcu` | [data/mcu_specs.csv](./data/mcu_specs.csv) |
| Designing ISRs, timers, ring buffers, DMA, FSMs, or sleep loops | Query `--domain patterns` | [data/embedded_patterns.csv](./data/embedded_patterns.csv) |
| Checking MISRA-C:2012, CERT-C, or linter rule remediation | Query `--domain misra` | [data/misra_rules.csv](./data/misra_rules.csv) |
| Reviewing, auditing, or refactoring `.c`, `.h`, `.cpp`, `.ino` files | Run `firmware_linter.py` | [scripts/firmware_linter.py](./scripts/firmware_linter.py) |
| End-to-end new firmware implementation | Follow the 4-Step Workflow below | All tools |

---

## Mandatory 4-Step Firmware Workflow

### Step 1: Analyze Target Hardware & Real-Time Constraints

Identify before writing any code:
1. **Target MCU** (exact part or family, Flash/SRAM budget, FPU/D-Cache presence, RTOS vs. bare-metal).
2. **Real-Time Domains** (interrupt sources, DMA streams, hard latency deadlines, watchdog requirements).
3. **Peripheral & Power Constraints** (ADC sharing, DMA-capable RAM banks, low-power sleep modes).

### Step 2: Query the Local Knowledge Base (BM25)

Always check MCU silicon pitfalls and applicable deterministic patterns before authoring drivers or application loops:

```bash
# 1. Inspect MCU specifications and hardware errata
python scripts/search_kb.py "STM32H743 DMA cache" --domain mcu

# 2. Retrieve deterministic architecture patterns
python scripts/search_kb.py "lock-free ring buffer ISR" --domain patterns

# 3. Look up MISRA-C / CERT-C rule rationale and compliant idioms
python scripts/search_kb.py "malloc dynamic allocation" --domain misra

# 4. Auto-route across domains or emit machine-readable JSON
python scripts/search_kb.py "ESP32 ADC2 WiFi IRAM_ATTR" --domain auto --json
```

### Step 3: Implement Deterministic Firmware

Apply the retrieved MCU constraints and patterns, comparing against [examples/good_firmware.ino](./examples/good_firmware.ino) (and avoiding the anti-patterns demonstrated in [examples/bad_firmware.ino](./examples/bad_firmware.ino)).

### Step 4: Run the Static Firmware Linter & Fix All Findings

Execute the linter on every created or modified source file or directory:

```bash
python scripts/firmware_linter.py path/to/firmware_or_dir
python scripts/firmware_linter.py path/to/firmware.ino --json --severity HIGH
python scripts/firmware_linter.py path/to/firmware.c --ignore EMB-008
```

- Exit code `0`: zero violations at or above `--severity`.
- Exit code `1`: one or more violations found; fix every `CRITICAL` and `HIGH` issue and re-run until clean.
- Exit code `2`: invalid path or no supported source files found.

---

## Hard Firmware Guardrails

Never ship generated embedded code that violates these invariants without explicit user sign-off:

1. **Zero Heap in Runtime Loops (`EMB-001`, `EMB-004`):** Do not use `malloc`, `calloc`, `realloc`, `free`, `new`, `delete`, Arduino `String`, or `std::string`. Use static arrays, fixed-block pools (`PAT-004`), or power-of-2 ring buffers (`PAT-003`).
2. **Zero Blocking Delays (`EMB-002`):** Do not use `delay()`, `delayMicroseconds()`, `HAL_Delay()`, or `_delay_ms()` in main/task loops. Use unsigned wrap-around-safe subtraction `(uint32_t)(now - last) >= interval` (`PAT-002`).
3. **Minimal, Lock-Free ISRs (`EMB-003`, `EMB-006`):** Keep ISRs strictly `O(1)`. Never call `Serial.print`, `printf`, `ESP_LOG*`, `delay*`, `malloc`, or non-`FromISR` RTOS APIs inside an ISR. Mark all ISR-mutated globals `volatile` (or `_Atomic`) and guard multi-byte reads with critical sections (`PAT-006`).
4. **Bounded Buffers & Bounded Waits (`EMB-005`, `EMB-007`):** Replace `strcpy`, `strcat`, `sprintf`, `gets`, `scanf` with `snprintf(buf, sizeof(buf), ...)` (`PAT-016`). Every hardware polling `while` loop must enforce an explicit timeout (`PAT-011`).
5. **Portable Types & Defensive Control Flow (`EMB-008`–`EMB-012`):** Prefer `<stdint.h>` fixed-width types (`uint8_t`, `int16_t`, `uint32_t`), brace all `if`/`for`/`while`/`else` bodies, include a top-level `default:` in every `switch`, avoid `goto`, and never write `=` inside `if`/`while` conditions.
6. **Hardware-Specific Memory & Errata Rules:** Respect DMA-accessible SRAM banks (no STM32F4 CCM or STM32H7 DTCM for DMA; RAM-only EasyDMA buffers on nRF52840), maintain D-Cache coherency on Cortex-M7 (`PAT-010`), place ESP32/ESP8266/RP2040 time-critical ISRs in RAM (`IRAM_ATTR` / `ICACHE_RAM_ATTR` / `__not_in_flash_func`), and disable MSP430 default WDT + unlock `LOCKLPM5` on boot.

---

## Reference Assets

- Knowledge Base: [data/mcu_specs.csv](./data/mcu_specs.csv), [data/embedded_patterns.csv](./data/embedded_patterns.csv), [data/misra_rules.csv](./data/misra_rules.csv)
- Tooling Scripts: [scripts/search_kb.py](./scripts/search_kb.py), [scripts/firmware_linter.py](./scripts/firmware_linter.py)
- Examples: [examples/bad_firmware.ino](./examples/bad_firmware.ino), [examples/good_firmware.ino](./examples/good_firmware.ino)
- Verification Suite: [tests/test_skill.py](./tests/test_skill.py)
