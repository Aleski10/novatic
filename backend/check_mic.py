"""
Quick standalone mic test — run this BEFORE main.py if you're getting
"near-silence" warnings, to check which microphone Windows is using by
default and whether it's actually picking up sound.

Run with:              python check_mic.py
Test a specific device: python check_mic.py 25
(use the index number shown in the device list below)
"""
import sys

import numpy as np
import sounddevice as sd

print("Available audio input devices:\n")
print(sd.query_devices())
print(f"\nDefault input device: {sd.query_devices(kind='input')['name']}")

device = int(sys.argv[1]) if len(sys.argv) > 1 else None
if device is not None:
    print(f"\nTesting device #{device} instead of the default...")

print("\nSpeak now — recording 4 seconds to test your mic level...")
audio = sd.rec(int(4 * 16000), samplerate=16000, channels=1, dtype="float32", device=device)
sd.wait()

peak = float(np.max(np.abs(audio)))
print(f"\nPeak level detected: {peak:.4f}")

if peak < 0.01:
    print(
        "⚠️  That's very quiet — likely causes:\n"
        "  1. Windows microphone permission is off for desktop apps:\n"
        "     Settings > Privacy & security > Microphone > "
        "'Let desktop apps access your microphone' = On\n"
        "  2. The wrong microphone is set as default (or wrong index passed above):\n"
        "     Settings > System > Sound > Input > choose the right device\n"
        "  3. The mic's input volume is turned down low in Windows Sound settings"
    )
else:
    print("✅ Mic is picking up sound fine.")
    if device is not None:
        print(f"   Add this to your .env to lock NovaTIC to this mic: INPUT_DEVICE={device}")
