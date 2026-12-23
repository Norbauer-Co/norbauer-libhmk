"""Exercise the startup Esc C functions with timed ADC and persistent-option stubs."""

from pathlib import Path
import subprocess
import tempfile


STUBS = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

typedef struct {
  bool profile_tones_disabled;
  uint8_t other_option;
} eeconfig_options_t;
static struct { eeconfig_options_t options; } saved;
#define eeconfig (&saved)
static unsigned now, reads, writes, starts, stops;
static unsigned tone_start[2], tone_stop[2];
static uint16_t level;
static enum { STEADY, STARTUP_SPIKE, BRIEF_PRESS, ONE_LOW_SAMPLE } scenario;

static void timer_delay(uint32_t ms) { now += ms; }
static uint16_t analog_read(uint8_t key) {
  assert(key == 0);
  assert(now >= 50 && "Do not check Esc before the full settling delay");
  reads++;
  if (scenario == STARTUP_SPIKE)
    return now < 50 ? 4095 : 2200;
  if (scenario == BRIEF_PRESS)
    return now < 60 ? 2650 : 2200;
  if (scenario == ONE_LOW_SAMPLE && now == 60)
    return 2399;
  return now < 160 ? level : 2200;
}
static void timer_buzzer_start(void) {
  assert(starts < 2);
  tone_start[starts++] = now;
}
static void timer_buzzer_stop(void) {
  assert(stops < 2);
  tone_stop[stops++] = now;
}
static bool write_options(const eeconfig_options_t *options) {
  saved.options = *options;
  writes++;
  return true;
}
#define EECONFIG_WRITE(field, value) write_options(value)
"""

TESTS = r"""
static void reset(bool muted) {
  now = reads = writes = starts = stops = 0;
  saved.options = (eeconfig_options_t){muted, 42};
  scenario = STEADY;
  level = 2200;
}
static void expect_unchanged(bool muted) {
  startup_handle_profile_tone_setting();
  assert(saved.options.profile_tones_disabled == muted);
  assert(saved.options.other_option == 42);
  assert(now == 70 && reads == 20);
  assert(writes == 0 && starts == 0 && stops == 0);
}
int main(void) {
  for (unsigned muted = 0; muted < 2; muted++) {
    // Released readings must not change either saved sound state.
    reset(muted);
    expect_unchanged(muted);
    reset(muted);
    level = 2399;
    expect_unchanged(muted);
    reset(muted);
    level = 0;
    expect_unchanged(muted);

    // Startup transients and a brief press must not toggle the preference.
    reset(muted);
    scenario = STARTUP_SPIKE;
    expect_unchanged(muted);
    reset(muted);
    scenario = BRIEF_PRESS;
    expect_unchanged(muted);
    reset(muted);
    scenario = ONE_LOW_SAMPLE;
    level = 2650;
    expect_unchanged(muted);

    // The threshold boundary and measured held value both toggle exactly once.
    const uint16_t held[] = {2400, 2650};
    for (unsigned i = 0; i < sizeof(held) / sizeof(held[0]); i++) {
      reset(muted);
      level = held[i];
      startup_handle_profile_tone_setting();
      assert(saved.options.profile_tones_disabled == !muted);
      assert(saved.options.other_option == 42 && writes == 1);
      assert(starts == 2 && stops == 2);
      assert(tone_start[0] == 70 && tone_stop[0] == 90);
      assert(tone_start[1] == 110 && tone_stop[1] == 130);
      assert(now == 180); // Wait for release at 160 ms, then another 20 ms.
    }
  }
  puts("Startup settling, released Esc, transient rejection, threshold boundary and persistent toggles passed");
  return 0;
}
"""


def main():
    root = Path(__file__).resolve().parents[1]
    source = (root / "src/main.c").read_text()
    # Compile the actual static startup functions without the unrelated MCU
    # startup and infinite main loop. No duplicate gesture implementation.
    start = source.index("#define STARTUP_SETTING_KEY")
    end = source.index("static void startup_play_profile_buzzer", start)
    with tempfile.TemporaryDirectory(prefix="libhmk-startup-test-") as tmp:
        work = Path(tmp)
        (work / "test.c").write_text(STUBS + source[start:end] + TESTS)
        subprocess.run([
            "cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
            str(work / "test.c"), "-o", str(work / "test"),
        ], check=True)
        subprocess.run([str(work / "test")], check=True, timeout=5)


if __name__ == "__main__":
    main()
