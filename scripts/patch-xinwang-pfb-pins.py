#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Patcht configs/PicoFightingBoard/BoardConfig.h auf die exakte GPIO-Pinbelegung
aus gp2040ce_backup_20270102022608203.gp2040 (GP2040-CE v0.8.0, Xinwang RP2040-USB2).

Verwendung:
    python3 scripts/patch-xinwang-pfb-pins.py gp2040-ce/configs/PicoFightingBoard/BoardConfig.h
"""
import re
import sys
from pathlib import Path

BOARD_LABEL = "Xinwang RP2040-USB2 (PFB)"

# Exakte Belegung aus gp2040ce_backup_20270102022608203.gp2040 (Profil 1 & 2 identisch)
PIN_MAP = {
     0: "GpioAction::ASSIGNED_TO_ADDON",  # I2C0 SDA (OLED)
     1: "GpioAction::ASSIGNED_TO_ADDON",  # I2C0 SCL (OLED)
     2: "GpioAction::BUTTON_PRESS_UP",  # AU / Up
     3: "GpioAction::BUTTON_PRESS_DOWN",  # AD / Down
     4: "GpioAction::BUTTON_PRESS_RIGHT",  # Right (getauscht lt. v0.8.0-Backup)
     5: "GpioAction::BUTTON_PRESS_LEFT",  # Left (getauscht lt. v0.8.0-Backup)
     6: "GpioAction::BUTTON_PRESS_B1",  # B1 / 3K
     7: "GpioAction::BUTTON_PRESS_B2",  # B2 / 4K
     8: "GpioAction::BUTTON_PRESS_L1",  # L1 / 4P
     9: "GpioAction::BUTTON_PRESS_R1",  # R1 / 3P
    10: "GpioAction::BUTTON_PRESS_B3",  # B3 / 1P
    11: "GpioAction::BUTTON_PRESS_B4",  # B4 / 2P
    12: "GpioAction::BUTTON_PRESS_L2",  # L2 / 2K
    13: "GpioAction::BUTTON_PRESS_R2",  # R2 / 1K
    14: "GpioAction::BUTTON_PRESS_FN",  # Fn (fnButtonPin=14)
    15: "GpioAction::ASSIGNED_TO_ADDON",  # RGB LED Data (ledOptions.dataPin=15)
    16: "GpioAction::BUTTON_PRESS_S1",  # S1 / SE (Select/Share)
    17: "GpioAction::BUTTON_PRESS_S2",  # S2 / ST (Start/Options)
    18: "GpioAction::BUTTON_PRESS_L3",  # L3
    19: "GpioAction::BUTTON_PRESS_R3",  # R3
    20: "GpioAction::BUTTON_PRESS_A1",  # A1 / Home
    21: "GpioAction::NONE",  # frei (z. B. fuer Side-Swap)
    22: "GpioAction::BUTTON_PRESS_A2",  # A2 / Touchpad (IO22)
    23: "GpioAction::NONE",
    24: "GpioAction::NONE",
    25: "GpioAction::NONE",
    26: "GpioAction::ASSIGNED_TO_ADDON",  # USB-Host D+ (PS5-Port)
    27: "GpioAction::ASSIGNED_TO_ADDON",  # USB-Host D- (PS5-Port)
    28: "GpioAction::NONE",
    29: "GpioAction::NONE",
}


def set_define(text: str, name: str, value: str, comment: str = "") -> tuple[str, str]:
    suffix = f"  // {comment}" if comment else ""
    new_line = f"#define {name} {value}{suffix}"
    pattern = re.compile(rf"^([ \t]*#define[ \t]+{re.escape(name)}[ \t]+).*$", re.MULTILINE)
    if pattern.search(text):
        return pattern.sub(lambda _: new_line, text, count=1), "replaced"
    endif_matches = list(re.finditer(r"^[ \t]*#endif\b.*$", text, re.MULTILINE))
    if endif_matches:
        pos = endif_matches[-1].start()
        return text[:pos] + new_line + "\n" + text[pos:], "inserted"
    return text.rstrip() + "\n" + new_line + "\n", "appended"


def patch_file(cfg_path: Path, keep_label: bool = False) -> None:
    if not cfg_path.is_file():
        raise FileNotFoundError(f"BoardConfig.h nicht gefunden: {cfg_path}")

    raw = cfg_path.read_text(encoding="utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    text = raw.replace("\r\n", "\n")

    if not keep_label:
        text, mode = set_define(text, "BOARD_CONFIG_LABEL", f'"{BOARD_LABEL}"')
        print(f"[{mode.upper():8s}] BOARD_CONFIG_LABEL -> \"{BOARD_LABEL}\"")

    for gpio in range(30):
        name = f"GPIO_PIN_{gpio:02d}"
        val = PIN_MAP[gpio]
        text, mode = set_define(text, name, val)
        print(f"[{mode.upper():8s}] {name} -> {val}")

    cfg_path.write_text(text.replace("\n", newline), encoding="utf-8")
    print(f"[OK] {cfg_path} erfolgreich gepatcht (30 GPIO-Pins).")


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--keep-label"]
    keep_label = "--keep-label" in sys.argv[1:]
    if not args:
        target = Path("configs/PicoFightingBoard/BoardConfig.h")
    else:
        target = Path(args[0])
    patch_file(target, keep_label=keep_label)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
