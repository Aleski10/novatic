"""
Quick standalone speaker test — run this if TTS runs with no errors but you
hear nothing. Plays a short test tone through a chosen output device so you
can figure out which one is your actual speakers/headphones (not a TV or
monitor connected over HDMI, which is often the Windows "default").

Uses each device's OWN native sample rate rather than a hardcoded one —
many devices (especially WASAPI endpoints) reject a rate they don't
natively support and raise "Invalid sample rate" instead of playing, which
looked like a crash rather than a real device incompatibility.

Run with:               python check_speaker.py
Test a specific device:  python check_speaker.py 8
(use the index number shown in the device list below)
"""
import sys

import numpy as np
import sounddevice as sd

print("Available audio output devices:\n")
print(sd.query_devices())
print(f"\nDefault output device: {sd.query_devices(kind='output')['name']}")

device = int(sys.argv[1]) if len(sys.argv) > 1 else None
if device is not None:
    print(f"\nTesting device #{device} instead of the default...")

info = sd.query_devices(device, kind="output")
sample_rate = int(round(info["default_samplerate"]))
print(f"Device native rate: {sample_rate}Hz, max channels: {info['max_output_channels']}")

print("\nPlaying a 2-second test tone — turn your volume up and listen...")
duration = 2.0
t = np.linspace(0, duration, int(sample_rate * duration), False)
tone = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)  # 440Hz = A4 note

try:
    sd.play(tone, samplerate=sample_rate, device=device)
    sd.wait()
except sd.PortAudioError as e:
    print(f"\n❌ Couldn't open this device at {sample_rate}Hz: {e}")
    print("   Try a different device index from the list above.")
    sys.exit(1)

print("\nDid you hear a beep?")
print("- If YES: add this to your .env: OUTPUT_DEVICE=" + str(device if device is not None else "<this device's index>"))
print("- If NO: try another index from the list above and run this again, "
      "e.g. python check_speaker.py 8")
