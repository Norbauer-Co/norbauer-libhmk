# Optional factory reset build

Factory reset is disabled by default. Enable it explicitly with
`python setup.py -k seneca --factory` (or `-k cato --factory`). This adds
`FACTORY_RESET_ON_FLASH=1` to the generated build flags. Normal builds omit both
the reset implementation and its flash marker.

A factory build resets all persistent keyboard configuration on its first
successful boot after each firmware programming operation: keymaps, macros,
calibration, profiles and global options. No separate full-chip erase is needed.
Profile 0 is selected and profile tones are enabled. The startup Esc mute gesture
is skipped on that boot so it cannot immediately undo the reset. The usual
one-second profile-0 startup tone then runs.

A four-byte completion marker sits immediately after the interrupt vector table
in the first firmware flash sector. The image contains a nonzero pending value;
the firmware programs it to zero only after erasing settings storage and
successfully writing every default. A linker assertion keeps the marker in the
first sector, which ordinary firmware programming rewrites. The upstream
configuration layout and version are unchanged. Storage errors stop startup;
an incomplete marker causes the reset to be retried on the next boot.

Later boots preserve settings and use the normal startup behavior, including
the Esc tone toggle. A configurator factory reset does not clear the marker.

On Seneca and Cato, normal startup waits 50 ms after ADC initialization, then
requires all 20 Esc readings, spaced 1 ms apart, to be at least 2400 ADC counts
before toggling the saved sound preference. This does not change the ADC
acquisition time or the delay between multiplexer channels.

Reflashing this same build restores the pending marker and rearms the reset even
when all old settings are retained. The old factory build's marker in settings
storage is ignored. Ordinary automatic sector erase/programming must remain
enabled in the programming tool; a separate chip-erase operation is unnecessary.
The running firmware erases settings storage only and programs the reserved
marker word without erasing its own program sector or the ROM bootloader.

Returning to the normal production build does not run this reset and preserves
settings unless the programming tool also erases them. The normal build has no
factory-marker logic. Reinstalling the factory build rearms it again.

Verify the uploaded image before starting it. After the first boot, its reserved
marker word intentionally differs from the file, so a later whole-image binary
comparison will show that word changed.

Normal build (the default):

```sh
python setup.py -k seneca
pio run -e seneca
```

Factory build:

```sh
python setup.py -k seneca --factory
pio run -e seneca
```

Replace `seneca` with `cato` in both commands to build Cato. Other keyboards
reject `--factory`. Copy `.pio/build/<keyboard>/firmware.bin` before switching
environments. The generated `platformio.ini` retains the selected mode until
setup runs again: rerun setup **without** `--factory` to return to normal builds.
On this development machine, Python and PlatformIO are available at
`/Users/yiayia01/.platformio/penv/bin/python` and
`/Users/yiayia01/.platformio/penv/bin/pio` respectively.

Validation:

```sh
python3 tools/test_factory_reset.py
python3 tools/test_startup_tones.py
python3 tools/test_macros.py
```

The reset tests use the real reset and default-initialization C code with
simulated persistent storage. They cover old muted settings and the old factory
marker, 100 later boots, reprogramming while preserving muted settings, manual
resets, and failures during erase or each write including the marker.
They do not test the physical flash, sensor readings or buzzer circuit.

For ST DfuSe Demo use the packaged `.dfu` file. For STM32CubeProgrammer or
dfu-util use the `.bin` file at application address `0x08000000`. Reconnect
normally after flashing, with BOOT released and no keys pressed. The first
boot intentionally discards any previous custom configuration.
