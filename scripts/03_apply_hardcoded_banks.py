#!/usr/bin/env python3
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

VALID_MODES = ("SELECT", "GPIO_PIN", "SLIDER_EDGE", "NONE")
CYW43_RESERVED_PINS = (23, 24, 25, 29)
GUARD_COMMENT = "// [PATCH_03_BANK_SWITCH_GUARD]"


def guard_board_config(board_name: str | None, gpio_pin: int) -> bool:
    if gpio_pin < 0 or not board_name:
        if gpio_pin >= 0:
            print("[INFO] Kein TARGET_BOARD gesetzt - BoardConfig.h-Guard uebersprungen.")
        return True

    board_hint = board_name.lower()
    if "pico2w" in board_hint or "pico2_w" in board_hint:
        if gpio_pin > 28 or gpio_pin in CYW43_RESERVED_PINS:
            print(
                f"[FEHLER] GPIO {gpio_pin} ist auf dem Pico 2 W ungueltig oder durch CYW43 "
                f"{CYW43_RESERVED_PINS} reserviert.",
                file=sys.stderr,
            )
            return False

    cfg_file = Path("configs") / board_name / "BoardConfig.h"
    if not cfg_file.is_file():
        print(f"[WARN] BoardConfig.h nicht gefunden: {cfg_file}")
        return True

    original = cfg_file.read_text(encoding="utf-8")

    # Kritische Peripherie-Konflikte (I2C, SPI, USB Host, LEDs) pruefen
    periph_pattern = re.compile(
        r"^\s*#define\s+((?:I2C\d?_PIN_(?:SDA|SCL)|SPI\d?_PIN_\w+|USB_PERIPHERAL_PIN_\w+|BOARD_LEDS_PIN))\s+"
        + str(gpio_pin)
        + r"\b",
        flags=re.MULTILINE,
    )
    for match in periph_pattern.finditer(original):
        print(
            f"[WARN] Konflikt in {cfg_file}: {match.group(1)} nutzt ebenfalls GPIO {gpio_pin}!",
            file=sys.stderr,
        )

    # GPIO_PIN_<NN> auf GpioAction::NONE bereinigen (verhindert Doppelbelegung)
    pin_macro = f"GPIO_PIN_{gpio_pin:02d}"
    pin_line_pattern = re.compile(
        rf"^(?P<indent>[ \t]*)#define\s+{pin_macro}\s+(?P<val>[^\r\n/]+?)(?P<tail>[ \t]*(?://.*)?)$",
        flags=re.MULTILINE,
    )

    changed = False

    def _guard_repl(m: re.Match[str]) -> str:
        nonlocal changed
        val = m.group("val").strip()
        if val in ("GpioAction::NONE", "-1"):
            return m.group(0)
        changed = True
        return f"{m.group('indent')}#define {pin_macro} GpioAction::NONE {GUARD_COMMENT} (vorher: {val})"

    updated = pin_line_pattern.sub(_guard_repl, original)
    if not changed:
        print(f"[SKIP] BoardConfig.h bereits konfliktfrei ({pin_macro}): {cfg_file}")
        return True

    cfg_file.write_text(updated, encoding="utf-8", newline="\n")
    print(f"[OK] Bereinigt: {cfg_file} ({pin_macro} -> GpioAction::NONE)")
    return True


def main() -> int:
    suppress_select = (
        "true" if os.environ.get("SUPPRESS_SELECT_OUTPUT", "true").strip().lower() == "true" else "false"
    )
    bank_mode = (os.environ.get("BANK_SWITCH_MODE", "SELECT") or "SELECT").strip().upper()
    raw_pin = (os.environ.get("BANK_SWITCH_GPIO_PIN", "-1") or "-1").strip()
    target_board = (os.environ.get("TARGET_BOARD") or os.environ.get("BOARD") or "").strip() or None

    if bank_mode not in VALID_MODES:
        print(
            f"[FEHLER] Ungueltiger BANK_SWITCH_MODE '{bank_mode}'. Erlaubt: {', '.join(VALID_MODES)}",
            file=sys.stderr,
        )
        return 1

    try:
        bank_pin = int(raw_pin)
    except ValueError:
        print(f"[FEHLER] BANK_SWITCH_GPIO_PIN muss eine ganze Zahl sein (erhalten: '{raw_pin}').", file=sys.stderr)
        return 1

    if not (-1 <= bank_pin <= 29):
        print(f"[FEHLER] BANK_SWITCH_GPIO_PIN muss zwischen -1 und 29 liegen (erhalten: {bank_pin}).", file=sys.stderr)
        return 1

    if bank_mode in ("GPIO_PIN", "SLIDER_EDGE") and bank_pin < 0:
        print(f"[FEHLER] Modus '{bank_mode}' erfordert einen gueltigen GPIO-Pin (0-29).", file=sys.stderr)
        return 1

    if bank_mode in ("GPIO_PIN", "SLIDER_EDGE"):
        if not guard_board_config(target_board, bank_pin):
            return 1

    script_dir = os.path.dirname(os.path.abspath(__file__))
    template_header = os.path.join(script_dir, "03_hardcoded_macros.h")
    target_header = os.path.join("headers", "addons", "hardcoded_macros.h")

    if not os.path.isfile(template_header):
        print(f"[FEHLER] Vorlage nicht gefunden: {template_header}", file=sys.stderr)
        return 1

    with open(template_header, "r", encoding="utf-8") as f:
        header_code = f.read()

    replacements = [
        (
            r"(constexpr\s+bool\s+SUPPRESS_SELECT_OUTPUT\s*=\s*)(?:true|false);",
            rf"\g<1>{suppress_select};",
            "SUPPRESS_SELECT_OUTPUT",
        ),
        (
            r"(constexpr\s+BankSwitchMode\s+BANK_SWITCH_MODE\s*=\s*)BankSwitchMode::\w+;",
            rf"\g<1>BankSwitchMode::{bank_mode};",
            "BANK_SWITCH_MODE",
        ),
        (
            r"(constexpr\s+int\s+BANK_SWITCH_GPIO_PIN\s*=\s*)-?\d+;",
            rf"\g<1>{bank_pin};",
            "BANK_SWITCH_GPIO_PIN",
        ),
    ]

    for pattern, repl, label in replacements:
        header_code, count = re.subn(pattern, repl, header_code, count=1)
        if count != 1:
            print(f"[FEHLER] Konnte {label} in 03_hardcoded_macros.h nicht setzen!", file=sys.stderr)
            return 1

    os.makedirs(os.path.dirname(target_header), exist_ok=True)
    with open(target_header, "w", encoding="utf-8", newline="\n") as f:
        f.write(header_code)
    print(
        f"[OK] Geschrieben: {target_header} "
        f"(SUPPRESS_SELECT_OUTPUT={suppress_select}, BANK_SWITCH_MODE={bank_mode}, BANK_SWITCH_GPIO_PIN={bank_pin})"
    )

    # src/gp2040.cpp patchen
    gp2040_cpp = os.path.join("src", "gp2040.cpp")
    if not os.path.isfile(gp2040_cpp):
        print(f"[FEHLER] {gp2040_cpp} nicht gefunden!", file=sys.stderr)
        return 1

    with open(gp2040_cpp, "r", encoding="utf-8") as f:
        src = f.read()

    include_line = '#include "addons/hardcoded_macros.h"'
    if include_line not in src:
        m_inc = re.search(r'(#include\s+"gp2040\.h"\s*\n)', src)
        if m_inc:
            src = src[: m_inc.end()] + include_line + "\n" + src[m_inc.end() :]
        else:
            src = include_line + "\n" + src
        print("[OK] #include in src/gp2040.cpp eingefuegt.")
    else:
        print("[INFO] #include in src/gp2040.cpp bereits vorhanden.")

    if "HardcodedMacros::process(" not in src:
        m_hk = re.search(r"^([ \t]*)(\w+)->hotkey\(\);", src, flags=re.MULTILINE)
        if m_hk:
            indent, var_name = m_hk.group(1), m_hk.group(2)
            inject = f"\n{indent}HardcodedMacros::process({var_name});"
            src = src[: m_hk.end()] + inject + src[m_hk.end() :]
            print(f"[OK] HardcodedMacros::process({var_name}) nach hotkey() eingefuegt.")
        else:
            m_proc = re.search(r"^([ \t]*)(\w+)->process\(\);", src, flags=re.MULTILINE)
            if not m_proc:
                print("[FEHLER] Konnte weder hotkey() noch process() in src/gp2040.cpp finden!", file=sys.stderr)
                return 1
            indent, var_name = m_proc.group(1), m_proc.group(2)
            inject = f"{indent}HardcodedMacros::process({var_name});\n"
            src = src[: m_proc.start()] + inject + src[m_proc.start() :]
            print(f"[OK] HardcodedMacros::process({var_name}) vor process() eingefuegt.")
    else:
        print("[INFO] HardcodedMacros::process(...) bereits vorhanden.")

    with open(gp2040_cpp, "w", encoding="utf-8", newline="\n") as f:
        f.write(src)

    print("[FERTIG] Patch 03 (Hardcoded Banks) abgeschlossen.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())