# deej Studio

A clean, Apple-style desktop app for a DIY **Arduino Nano volume mixer**: 5 knobs, an OLED screen and buttons.
Each knob controls whatever you choose: master volume, an app (Spotify, Discord, your browser…), the mic,
a specific headset or speaker, or even screen brightness. No config files, no console window.

![deej Studio (dark)](docs/screenshot-dark.png)

## Download

**[⬇ Download the latest installer](../../releases/latest)**, then run **`deej Studio Setup.exe`** → Next → Install.

- Windows 10/11. No Python or admin rights needed.
- Windows may say *"Windows protected your PC"* because the app isn't code-signed. Click **More info → Run anyway**.
- Prefer no install? Download **`deej Studio portable.zip`**, unzip it and run `deej Studio.exe`.
- The Arduino sketch is included: Start menu → **deej Studio Arduino sketch**.

## Features

- **Knobs:** each one can control master volume, the microphone, any app, *everything else*, the active window,
  system sounds, a specific speaker/headset/mic, or screen brightness (DDC/CI monitors too).
- **Drag to arrange:** put the knob cards in the same order as your real mixer; the OLED follows.
- **Calibrate:** turn all knobs down → *Set 0%*, all up → *Set 100%*. Every knob then reaches exactly 0 and 100.
- **Buttons:** wire buttons to any of D2–D12 and press them, and they show up by themselves. Choose what a
  *press* and a *hold* do: mute mic / speakers / system sounds / a knob, play-pause, next, previous,
  any keyboard shortcut, or open an app or website.
- **Mixer screen:** a NANARI intro, live bars, and a **GIF that plays when the mixer is idle**. The GIF can be
  streamed from the app or **stored on the Nano itself**. The app compresses it to fit and shows the frames,
  flash and RAM it uses.
- **Volume popup:** the normal Windows volume popup for the master knob, or a clean floating popup for every knob.
- **Audio devices:** pick which speaker/headset *Master* controls and which mic *Microphone* controls.
- Light and dark mode, starts with Windows (optional), lives in the tray, auto-detects the Nano and reconnects.

<p float="left">
  <img src="docs/screenshot-light.png" width="56%" />
  <img src="docs/mixer-screen.png" width="34%" />
</p>

## Hardware

| Part | Connection |
|------|------------|
| Arduino Nano | USB to the PC |
| 5 × potentiometer (10 kΩ) | middle pins to **A0, A1, A2, A3, A7**; outer pins to 5V and GND |
| SSD1306 128×64 OLED (I2C, 0x3C) | SDA → **A4**, SCL → **A5**, VCC → 5V, GND → GND |
| Buttons (optional) | between any of **D2–D12** and **GND** (no resistor needed) |

⚠ Don't use **D0 or D1** for buttons. They're the USB serial pins.

### Upload the sketch

1. Install the [Arduino IDE](https://www.arduino.cc/en/software) and, in *Library Manager*,
   **Adafruit SSD1306** and **Adafruit GFX Library**.
2. Open `deej_studio_mixer/deej_studio_mixer.ino`, choose *Board: Arduino Nano* and your COM port, and upload.
   (Quit deej Studio first so the COM port is free.)
3. Knob order on the screen: change `barOrder` near the top of the sketch, or just drag the cards in the app.

The sketch talks at 250000 baud: knobs send `512|1023|0|300|800`, buttons send `B3:1` / `B3:0`.
The original [deej](https://github.com/omriharel/deej) sketch (`v|v|v|v|v` at 9600 baud) also works for the knobs.

### Store a GIF on the mixer

In the app: **Mixer screen** → choose a GIF → **Save to Arduino sketch…**. This writes `sleep_gif.h` next to
the `.ino`. Then upload the sketch again. The Nano plays the GIF from its own flash when idle, even with the
PC app closed.

## Run or build from source

- **Run:** install Python 3.10+, then double-click **`Install deej Studio.bat`** (installs the packages and
  adds a desktop shortcut).
- **Build the installer on your PC:** double-click **`Build installer.bat`**. The result is
  `installer\Output\deej Studio Setup.exe`.
- **Build on GitHub:** push a version tag and GitHub Actions builds the installer and attaches it to a
  Release automatically:

  ```
  git tag v2.0
  git push origin v2.0
  ```

  You can also run it by hand: **Actions → Build Windows installer → Run workflow**.

## Troubleshooting

- **"Port is in use":** close `deej.exe`, the Arduino IDE Serial Monitor, or anything else using the COM port.
- **No GIF / no NANARI at start-up:** the Nano has an old sketch. Upload `deej_studio_mixer.ino` again.
  *Mixer screen* tells you whether the sketch is up to date, and **Show on mixer now** tests it straight away.
- Settings: `%USERPROFILE%\.deej_studio\config.json`. Error log: `%USERPROFILE%\.deej_studio\log.txt`.
- From source: run **`Troubleshoot.bat`** to see errors in a console window.

## Credits

Inspired by [deej](https://github.com/omriharel/deej) by Omri Harel. deej Studio is a separate app
with its own sketch, and it also works with deej's knob protocol.
