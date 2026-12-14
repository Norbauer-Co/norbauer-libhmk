# One-time factory reset build

This special branch resets all persistent keyboard configuration on its first
successful boot: keymaps, macros, calibration, profiles and global options.
Profile 0 is selected and profile tones are enabled. The startup Esc mute gesture
is skipped on that boot so it cannot immediately undo the reset. The usual
one-second profile-0 startup tone then runs.

An eight-byte completion marker occupies the last eight bytes of the existing
8192-byte wear-leveling cache, outside `eeconfig_t`. A compile-time assertion
prevents overlap. The upstream configuration layout and version are unchanged.
The marker is saved only after erasing the settings storage and successfully
writing every default. Storage errors stop startup; a missing or incomplete
marker causes the reset to be retried on the next boot.

Later boots preserve settings and use the normal startup behavior, including
the Esc tone toggle. A configurator factory reset does not clear the marker.
Reflashing this same build while preserving the settings flash does not rearm
the one-time reset. A full chip erase clears the marker and rearms it. The build
erases settings storage only, never its own program or the STM32 ROM bootloader.

Build each board and copy its output before switching environments:

```sh
/Users/yiayia01/.platformio/penv/bin/python setup.py -k seneca
/Users/yiayia01/.platformio/penv/bin/pio run -e seneca

/Users/yiayia01/.platformio/penv/bin/python setup.py -k cato
/Users/yiayia01/.platformio/penv/bin/pio run -e cato
```

Validation:

```sh
python3 tools/test_factory_reset.py
python3 tools/test_macros.py
```

The reset tests use the real reset and default-initialization C code with
simulated persistent storage. They cover old muted settings, 100 later boots,
manual resets, and failures during erase or each write including the marker.
They do not test the physical flash, sensor readings or buzzer circuit.

For ST DfuSe Demo use the packaged `.dfu` file. For STM32CubeProgrammer or
dfu-util use the `.bin` file at application address `0x08000000`. Reconnect
normally after flashing, with BOOT released and no keys pressed. The first
boot intentionally discards any previous custom configuration.
