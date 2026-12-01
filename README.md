<!-- ===================== ANIMATED HEADER ===================== -->
<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=6,12,24&height=220&section=header&text=embedded-c-pro-skill&fontSize=52&fontColor=ffffff&animation=fadeIn&fontAlignY=36&desc=Deterministic%20Embedded%20C%2FC%2B%2B%20%7C%20Silicon%20Errata%20%7C%20MISRA-C%3A2012%20%2F%20CERT-C&descSize=17&descAlignY=58" alt="embedded-c-pro-skill header" width="100%" />

<a href="https://github.com/truong2903/embedded-c-pro-skill">
  <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=20&duration=3000&pause=900&color=00D4FF&center=true&vCenter=true&width=820&lines=Domain-Intelligence+AI+Agent+Skill;Hardware-Aware+Firmware+Engineering;Okapi+BM25+Offline+Knowledge+Retrieval;Static+MISRA-C%3A2012+%2F+CERT-C+Safety+Auditing;Python+3.9%2B+%7C+Standard+Library+Only" alt="Typing animation" />
</a>

<br/>

[![Python 3.9+ Zero Dependencies](https://img.shields.io/badge/Python-3.9%2B%20Stdlib%20Only-3776AB?logo=python&logoColor=white&style=for-the-badge)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg?style=for-the-badge)](./LICENSE)
[![Agent Compatible](https://img.shields.io/badge/Agents-Antigravity%20%7C%20Claude%20Code%20%7C%20Cursor%20%7C%20Codex-6e40c9?style=for-the-badge)](#installation)
[![Static Rules](https://img.shields.io/badge/Linter%20Rules-EMB--001%20..%20EMB--012-d97706?style=for-the-badge)](#static-linter-rules-emb-001--emb-012)
[![Unit Tests](https://img.shields.io/badge/Tests-24%20Passing-16a34a?style=for-the-badge)](#running-tests)

<br/>

⚡ **Zero Dependencies** &nbsp;•&nbsp; 🔌 **100% Offline** &nbsp;•&nbsp; 🛡️ **12 Static Safety Rules** &nbsp;•&nbsp; 🧠 **54 Curated Records**

</div>

<br/>

A zero-dependency **Domain-Intelligence AI Agent Skill** for deterministic embedded C/C++ and Arduino firmware engineering, silicon errata lookup, and static MISRA-C:2012 / CERT-C safety auditing.

Built around progressive disclosure (`SKILL.md`), curated hardware & firmware datasets (`data/*.csv`), a local Okapi BM25 retrieval engine (`scripts/search_kb.py`), and a comment/string-aware static firmware linter (`scripts/firmware_linter.py`) requiring **Python 3.9+ standard library only**.

<img src="https://user-images.githubusercontent.com/73097560/115834477-dbab4500-a447-11eb-908a-139a6edaec5c.gif" width="100%" alt="divider" />

## 🧭 Overview & Domain-Intelligence Architecture

```text
  User Firmware Task
          │
          ▼
   ┌──────────────┐     1. Analyze MCU, ISR, DMA & timing constraints
   │   SKILL.md   │
   └──────┬───────┘
          │
          ▼
   ┌──────────────────────┐     2. Query local CSV datasets via BM25
   │ scripts/search_kb.py │ ◄── data/{mcu_specs,embedded_patterns,misra_rules}.csv
   └──────┬───────────────┘
          │
          ▼
   ┌──────────────────────┐     3. Implement deterministic C/C++/.ino firmware
   │  Target Firmware     │
   └──────┬───────────────┘
          │
          ▼
   ┌─────────────────────────────┐     4. Strip comments/strings -> run EMB-001..012
   │ scripts/firmware_linter.py  │ ──► Exit 1? Fix violations & re-run until Exit 0
   └─────────────────────────────┘
```

### 🎯 Why Use This Skill?

- 🔬 **Hardware-Aware Before Code Generation:** Surfaces silicon-specific traps (e.g., STM32H7 D-Cache coherency & DTCM DMA restrictions, ESP32 ADC2/Wi-Fi conflicts & `IRAM_ATTR`, nRF52840 RAM-only EasyDMA buffers, MSP430 default-enabled WDT & `LOCKLPM5`).
- ⚙️ **Deterministic Runtime Patterns:** Provides copy-ready idioms for lock-free SPSC ring buffers, wrap-around-safe `millis()` timers, PRIMASK critical sections, static memory pools, and FreeRTOS `*FromISR()` signaling.
- 🧹 **Zero-False-Positive Comment/String Lexer:** Strips `//`, `/* ... */`, `"..."`, and `'...'` (handling escaped quotes and `\\\n` continuations) while preserving exact 1-based line and column offsets.
- 📴 **100% Offline & Portable:** Pure Python 3.9+ stdlib — no `pip install`, no external APIs, ASCII-safe CLI output on Windows/Linux/macOS.

<img src="https://user-images.githubusercontent.com/73097560/115834477-dbab4500-a447-11eb-908a-139a6edaec5c.gif" width="100%" alt="divider" />

## 📚 Knowledge Base Coverage

| Dataset | Records | Contents |
| :--- | :---: | :--- |
| [data/mcu_specs.csv](./data/mcu_specs.csv) | 18 MCUs | Clock, Flash/SRAM, supply voltage, ADC resolution, peripherals, low-power sleep current, toolchains, and silicon pitfalls for **AVR** (`ATmega328P`, `ATmega2560`, `ATtiny85`), **ESP32/ESP8266** (`ESP32-WROOM-32`, `S3`, `C3`, `C6`, `ESP8266`), **STM32** (`F103C8T6`, `F407VG`, `H743VI`, `L476RG`, `G431CB`), **Raspberry Pi** (`RP2040`, `RP2350`), **Nordic** (`nRF52840`, `nRF5340`), and **TI** (`MSP430FR5994`). |
| [data/embedded_patterns.csv](./data/embedded_patterns.csv) | 18 Patterns | `PAT-001`–`PAT-018`: Deferred ISR processing, rollover-safe timers, SPSC ring buffers, fixed-block memory pools, table-driven FSMs, PRIMASK critical sections, WDT heartbeat supervision, shift-register button debouncing, DMA double-buffering, Cortex-M7 D-Cache maintenance, I2C 9-clock bus recovery, COBS/CRC-16 framing, Q15/Q31 fixed-point math, `WFI` sleep, atomic MMIO (`BSRR`), `snprintf` safety, FreeRTOS task notifications, and `.noinit` reset telemetry. |
| [data/misra_rules.csv](./data/misra_rules.csv) | 18 Rules | MISRA-C:2012, CERT-C, and Embedded Real-Time safety rules with rationale, non-compliant/compliant C examples, and direct cross-links to `EMB-001`–`EMB-012`. |

<img src="https://user-images.githubusercontent.com/73097560/115834477-dbab4500-a447-11eb-908a-139a6edaec5c.gif" width="100%" alt="divider" />

<a id="installation"></a>

## 📦 Installation

Clone this repository directly into your AI coding agent's workspace or global skills directory:

| Agent / Tool | Workspace Scope | Global Scope |
| :--- | :--- | :--- |
| **Antigravity** | `git clone https://github.com/truong2903/embedded-c-pro-skill.git .agent/skills/embedded-c-pro-skill` *(or `.agents/skills/embedded-c-pro-skill`)* | `git clone https://github.com/truong2903/embedded-c-pro-skill.git ~/.gemini/config/skills/embedded-c-pro-skill` |
| **Claude Code** | `git clone https://github.com/truong2903/embedded-c-pro-skill.git .claude/skills/embedded-c-pro-skill` | `git clone https://github.com/truong2903/embedded-c-pro-skill.git ~/.claude/skills/embedded-c-pro-skill` |
| **Cursor** | `git clone https://github.com/truong2903/embedded-c-pro-skill.git .cursor/skills/embedded-c-pro-skill` | `git clone https://github.com/truong2903/embedded-c-pro-skill.git ~/.cursor/skills/embedded-c-pro-skill` |
| **Codex** | `git clone https://github.com/truong2903/embedded-c-pro-skill.git .codex/skills/embedded-c-pro-skill` | `git clone https://github.com/truong2903/embedded-c-pro-skill.git ~/.codex/skills/embedded-c-pro-skill` |

> 🐍 Requires **Python 3.9+** (`python3` on Linux/macOS, `python` on Windows). No third-party packages required.

<img src="https://user-images.githubusercontent.com/73097560/115834477-dbab4500-a447-11eb-908a-139a6edaec5c.gif" width="100%" alt="divider" />

## 💻 CLI Usage & Example Outputs

### 🔎 1. Query the Local Knowledge Base (`scripts/search_kb.py`)

Supports `--domain auto|mcu|patterns|misra|all`, `-n/--top-k`, `--json`, and `--list-domains`:

```bash
python scripts/search_kb.py "STM32H743 DMA cache" --domain mcu
```

Example output:

```markdown
## Knowledge Base Search: `STM32H743 DMA cache`
- Domain: `mcu` (requested: `mcu`)
- Matches: 5

### 1. [MCU] STM32H743VI (score: 9.3938)
- **Family / Arch:** STM32H7 | ARM Cortex-M7 32-bit (DP-FPU + L1 Cache)
- **Resources:** 480 MHz | Flash 2048 KB | SRAM 1024 KB | Vdd 1.62-3.6 V | ADC 16-bit
- **Interfaces:** 4xUSART,4xUART,6xSPI,4xI2C,2xFDCAN,USB OTG,Ethernet,SDMMC,LTDC
- **Low Power:** 2.4 uA | **Toolchain:** STM32CubeIDE,arm-none-eabi-gcc,Zephyr
- **Key Pitfalls:** D-Cache coherency causes stale DMA reads or corrupt writes unless buffers are 32-byte aligned and cleaned/invalidated via SCB_CleanDCache_by_Addr/SCB_InvalidateDCache_by_Addr or placed in MPU non-cacheable SRAM; DTCM RAM (0x20000000) is unreachable by BDMA/DMA1/DMA2 and BDMA only accesses SRAM4 in D3 domain; VOS0 480 MHz requires specific LDO/SMPS power sequencing
```

JSON mode for agent or pipeline consumption:

```bash
python scripts/search_kb.py "lock-free ring buffer ISR" --domain patterns --json
python scripts/search_kb.py "malloc dynamic allocation" --domain misra
python scripts/search_kb.py --list-domains
```

### 🛡️ 2. Audit Firmware with the Static Linter (`scripts/firmware_linter.py`)

Scans `.c`, `.h`, `.cpp`, `.hpp`, `.cc`, `.hh`, `.ino`, and `.pde` files or directories. Exits `0` when clean, `1` when findings pass filters, and `2` on invalid path/arguments.

```bash
python scripts/firmware_linter.py examples/bad_firmware.ino
```

Example output (detects all 12 rules `EMB-001`–`EMB-012` while ignoring comment/string trap lines):

```text
Firmware Linter Report: 1 file(s) scanned, 20 finding(s)
Severity summary: CRITICAL=6, HIGH=6, MEDIUM=8, LOW=0

[HIGH] EMB-006 (EMB-STD-004) examples\bad_firmware.ino:17:1 - Global variable 'g_irq_counter' is modified inside ISR 'on_button_isr' without 'volatile' or '_Atomic'.
  Code: int g_irq_counter = 0;
  Fix : Qualify 'g_irq_counter' as 'volatile' (and use atomic critical sections for multi-byte access on 8/16-bit MCUs, PAT-006).
...
[CRITICAL] EMB-003 (EMB-STD-002) examples\bad_firmware.ino:23:3 - Forbidden non-ISR-safe / blocking call 'Serial.println()' inside ISR 'on_button_isr'.
  Code: Serial.println("Button pressed inside ISR!"); // EMB-003
  Fix : Defer logging/processing out of the ISR via a volatile flag, SPSC ring buffer (PAT-003), or FreeRTOS *FromISR() API (PAT-017).
...
```

Verify the refactored firmware passes cleanly:

```bash
python scripts/firmware_linter.py examples/good_firmware.ino
```

```text
Firmware Linter Report: 1 file(s) scanned, 0 finding(s)
Severity summary: CRITICAL=0, HIGH=0, MEDIUM=0, LOW=0
PASS: No static firmware safety violations detected.
```

Additional CLI flags:

```bash
python scripts/firmware_linter.py src/ --json --severity HIGH
python scripts/firmware_linter.py src/ --ignore EMB-008,EMB-009
```

<img src="https://user-images.githubusercontent.com/73097560/115834477-dbab4500-a447-11eb-908a-139a6edaec5c.gif" width="100%" alt="divider" />

<a id="static-linter-rules-emb-001--emb-012"></a>

## 🚨 Static Linter Rules (`EMB-001` – `EMB-012`)

The linter identifies ISR bodies across AVR (`ISR(...)`, `SIGNAL(...)`), ESP32/ESP8266 (`IRAM_ATTR`, `ICACHE_RAM_ATTR`), ARM Cortex-M (`*_IRQHandler`, `*_Handler`, `HAL_*Callback`), `__attribute__((interrupt))`, and `attachInterrupt(...)` registrations.

| Rule ID | Severity | Standard Reference | What It Detects |
| :--- | :--- | :--- | :--- |
| `EMB-001` | 🔴 `CRITICAL` | MISRA-C:2012 Dir 4.12 / Rule 21.3 | Dynamic heap allocation (`malloc`, `calloc`, `realloc`, `free`, `strdup`, `strndup`, `new`, `delete`) |
| `EMB-002` | 🟠 `HIGH` | EMB-STD-001 | Blocking delays (`delay`, `delayMicroseconds`, `HAL_Delay`, `_delay_ms`, `_delay_us`, `sleep`, `usleep`) outside ISRs |
| `EMB-003` | 🔴 `CRITICAL` | EMB-STD-002 | Forbidden ISR calls (`Serial*.print*`, `printf`, `ESP_LOG*`, blocking delays, heap APIs, non-`FromISR` FreeRTOS calls) |
| `EMB-004` | 🟠 `HIGH` | EMB-STD-003 | Heap-backed dynamic C++ string classes (`String`, `std::string`) |
| `EMB-005` | 🔴 `CRITICAL` | CERT-C STR31-C / MISRA Rule 21.6 | Unbounded string & unsafe stdio calls (`strcpy`, `strcat`, `sprintf`, `vsprintf`, `gets`, `scanf`, `sscanf`) |
| `EMB-006` | 🟠 `HIGH` | EMB-STD-004 | File-scope globals modified inside an ISR without `volatile` or `_Atomic` |
| `EMB-007` | 🟠 `HIGH` | EMB-STD-005 | Empty `while (...) ;` or `while (...) { }` busy-wait loops lacking a bounded timeout |
| `EMB-008` | 🟡 `MEDIUM` | MISRA-C:2012 Dir 4.6 | Platform-dependent basic integer types (`int`, `short`, `long`, `unsigned long`, etc.) in declarations |
| `EMB-009` | 🟡 `MEDIUM` | MISRA-C:2012 Rule 15.6 | Unbraced `if` / `else` / `for` / `while` control-flow bodies |
| `EMB-010` | 🟡 `MEDIUM` | MISRA-C:2012 Rule 16.4 | `switch` statements missing a top-level `default:` label (ignores nested `switch` defaults) |
| `EMB-011` | 🟡 `MEDIUM` | MISRA-C:2012 Rule 15.1 | `goto` statements |
| `EMB-012` | 🟠 `HIGH` | MISRA-C:2012 Rule 14.4 | Single `=` assignment inside `if (...)` or `while (...)` conditions |

<img src="https://user-images.githubusercontent.com/73097560/115834477-dbab4500-a447-11eb-908a-139a6edaec5c.gif" width="100%" alt="divider" />

## 🗂️ Repository Structure

```text
embedded-c-pro-skill/
├── SKILL.md                  # Agent skill instructions, routing table, and guardrails
├── README.md                 # Project documentation and CLI guide
├── LICENSE                   # MIT License
├── .gitignore                # Python/OS/IDE ignores
├── data/
│   ├── mcu_specs.csv         # 18 MCU datasheets & silicon errata
│   ├── embedded_patterns.csv # 18 deterministic embedded C/C++ patterns
│   └── misra_rules.csv       # 18 MISRA-C:2012 / CERT-C / real-time safety rules
├── scripts/
│   ├── search_kb.py          # Zero-dependency Okapi BM25 search CLI
│   └── firmware_linter.py    # Comment- & string-aware static firmware analyzer
├── examples/
│   ├── bad_firmware.ino      # Intentional anti-pattern & comment/string-trap fixture
│   └── good_firmware.ino     # Production-grade deterministic refactor (0 findings)
└── tests/
    └── test_skill.py         # 24 unit & integration tests (unittest)
```

<img src="https://user-images.githubusercontent.com/73097560/115834477-dbab4500-a447-11eb-908a-139a6edaec5c.gif" width="100%" alt="divider" />

<a id="running-tests"></a>

## ✅ Running Tests

```bash
python -m unittest discover -s tests -v
```

Covers CSV schema/integrity validation, BM25 tokenization and domain routing, CRLF-safe comment/string stripping, all 12 static rules (`EMB-001`–`EMB-012`), CLI filtering flags, and end-to-end verification against `examples/bad_firmware.ino` and `examples/good_firmware.ino`.

<img src="https://user-images.githubusercontent.com/73097560/115834477-dbab4500-a447-11eb-908a-139a6edaec5c.gif" width="100%" alt="divider" />

## 🧩 Extending the Knowledge Base

1. Append entries to `data/mcu_specs.csv`, `data/embedded_patterns.csv`, or `data/misra_rules.csv`, preserving exact column headers and quoting any field containing commas.
2. Add corresponding assertions in `tests/test_skill.py` and run `python -m unittest discover -s tests -v`.

<img src="https://user-images.githubusercontent.com/73097560/115834477-dbab4500-a447-11eb-908a-139a6edaec5c.gif" width="100%" alt="divider" />

## 📄 License

Licensed under the [MIT License](./LICENSE).

<!-- ===================== ANIMATED FOOTER ===================== -->
<div align="center">

<br/>

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&size=16&duration=2500&pause=1000&color=16A34A&center=true&vCenter=true&width=600&lines=Deterministic+firmware.+Zero+dependencies.;Lint+it.+Fix+it.+Ship+it." alt="Footer typing animation" />

<img src="https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=6,12,24&height=120&section=footer&animation=fadeIn" alt="footer" width="100%" />

</div>
