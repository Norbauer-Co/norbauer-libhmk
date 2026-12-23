import sys

sys.path.append("scripts")

import argparse
import configparser
import os
import scripts.utils as utils


if __name__ == "__main__":
    keyboards = [
        keyboard
        for keyboard in os.listdir("keyboards")
        if os.path.isdir(os.path.join("keyboards", keyboard))
    ]

    parser = argparse.ArgumentParser(description="PlatformIO Project Setup")
    parser.add_argument(
        "--keyboard", "-k", choices=keyboards, required=True, help="Select a keyboard"
    )
    parser.add_argument(
        "--factory", action="store_true",
        help="Reset saved settings once after each flash (Seneca/Cato only)",
    )
    args = parser.parse_args()
    if args.factory and args.keyboard not in ("seneca", "cato"):
        parser.error("--factory is supported only for Seneca and Cato")

    keyboard: str = args.keyboard
    driver = utils.get_driver(keyboard)

    build_flags = ["${env.build_flags}"]
    if args.factory:
        build_flags.append("-DFACTORY_RESET_ON_FLASH=1")
    build_src_flags = [
        "${env.build_src_flags}",
        "-Werror",
        "-Wall",
        "-Wextra",
        "-Wsign-conversion",
        "-Wswitch-default",
        "-Wswitch",
        "-Wdouble-promotion",
        "-Wstrict-prototypes",
        "-Wno-unused-parameter",
    ]
    extra_scripts = [
        "pre:scripts/get_deps.py",
        "pre:scripts/validate.py",
        "pre:scripts/make.py",
        "pre:scripts/metadata.py",
    ]
    lib_deps = ["https://github.com/hathach/tinyusb.git#0.20.0"]

    pio_config = configparser.ConfigParser()
    pio_config[f"env:{keyboard}"] = {
        "board": driver.platformio.board,
        "board_build.ldscript": f"linker/{driver.platformio.ldscript}",
        "build_flags": "\n".join(build_flags),
        "build_src_filter": "${env.build_src_filter}",
        "build_src_flags": "\n".join(build_src_flags),
        "extra_scripts": "\n".join(extra_scripts),
        "framework": driver.platformio.framework,
        "lib_deps": "\n".join(lib_deps),
        "platform": driver.platformio.platform,
        "upload_protocol": "dfu",
    }

    with open("platformio.ini", "w") as f:
        pio_config.write(f)
