<p align="center"><img src="docs/logo.png" alt="QMIK" width="640"></p>

<h1 align="center"><img src="docs/icon.png" width="44" align="top"> deej Studio</h1>

A clean, Apple-style Windows app for a DIY **Arduino Nano volume mixer**: 5 knobs, an OLED screen and buttons.
Turn a knob to change the volume of anything: your whole PC, one app, your mic, a specific headset, or even
your screen brightness. No config files, no console window: install it and it just works.

<p align="center">
  <a href="https://www.virustotal.com/gui/file/077bd5469156c495b0506f067a9a2e18068d19c90a7d4548331bfb6d85ec6a67?nocache=1">
    <img src="https://img.shields.io/badge/VirusTotal-0%2F57%20clean-brightgreen?logo=virustotal&logoColor=white" alt="VirusTotal: 0/57 clean">
  </a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-blue" alt="Windows 10/11">
</p>

![deej Studio (light)](docs/screenshot-light.png)

> ✅ **Safe to install** — scanned clean by every antivirus on VirusTotal. [See the scan ↓](#️-is-it-safe)

## ⬇ Download

**[Get the latest installer](../../releases/latest)**, then run **`deej Studio Setup.exe`** → Next → Install.

| | |
|---|---|
| **Works on** | Windows 10 / 11 |
| **Needs** | Nothing else. No Python, no admin rights |
| **No install?** | Download **`deej Studio portable.zip`**, unzip it, run `deej Studio.exe` |
| **Arduino sketch** | Included: Start menu → **deej Studio Arduino sketch** |

> Windows may show *"Windows protected your PC"* because the app isn't code-signed.
> Click **More info → Run anyway**.

---

## 🛡️ Is it safe?

**Yes.** The installer was scanned with **[VirusTotal](https://www.virustotal.com/gui/file/077bd5469156c495b0506f067a9a2e18068d19c90a7d4548331bfb6d85ec6a67?nocache=1)**,
which runs the file through **57 different antivirus engines** at once (Microsoft Defender, Kaspersky, Avast,
Bitdefender and more). **None of them flagged it as malicious.**

[![VirusTotal: 0 of 57 security vendors flagged this file](docs/virustotal.png)](https://www.virustotal.com/gui/file/077bd5469156c495b0506f067a9a2e18068d19c90a7d4548331bfb6d85ec6a67?nocache=1)

> **0 / 57 — No security vendors flagged this file as malicious.**
> 🔗 **Check it yourself:** [full VirusTotal report](https://www.virustotal.com/gui/file/077bd5469156c495b0506f067a9a2e18068d19c90a7d4548331bfb6d85ec6a67?nocache=1)
> &nbsp;·&nbsp; File: `deej Studio Setup.exe` (v2.2)
> &nbsp;·&nbsp; SHA-256: `077bd5469156c495b0506f067a9a2e18068d19c90a7d4548331bfb6d85ec6a67`

**What is VirusTotal?** It's a free Google-owned service that scans any file with dozens of antivirus programs
and shows the combined result. A green *0 / 57* means every engine considers the file clean.

**Why trust this app?**

- ✅ **0 / 57 on VirusTotal** — click the report above to verify the live result.
- ✅ **Open source** — all the code is in this repo for anyone to read.
- ✅ **Built in the open** — the `.exe` is built automatically by [GitHub Actions](.github/workflows/build.yml)
  from this code, so the download matches what you see here.

> ℹ️ Windows may still warn *"Windows protected your PC"* on first run. That's **SmartScreen**, and it appears
> for any new app that hasn't paid for a code-signing certificate (~$100–400/year) — it is **not** a virus warning.
> Click **More info → Run anyway**.

---

## Contents

1. [Main window](#1-main-window)
2. [Setting up a knob](#2-setting-up-a-knob)
3. [Arranging the knobs](#3-arranging-the-knobs)
4. [Calibration](#4-calibration)
5. [Mixer buttons](#5-mixer-buttons)
6. [Volume popup](#6-volume-popup)
7. [The mixer's screen (OLED) and GIFs](#7-the-mixers-screen-oled-and-gifs)
8. [Audio devices (headset / speakers / mic)](#8-audio-devices-headset--speakers--mic)
9. [Settings](#9-settings)
10. [Light and dark mode](#10-light-and-dark-mode)
11. [Hardware and wiring](#11-hardware-and-wiring)
12. [Uploading the Arduino sketch](#12-uploading-the-arduino-sketch)
13. [Building from source](#13-building-from-source)
14. [Troubleshooting](#14-troubleshooting)

---

## 1. Main window

![Main window](docs/main-muted-button.png)

- **Status line** (top left): a green dot means *Connected · COM3*. deej Studio **finds the Arduino by itself** and
  **reconnects automatically** if you unplug it. Orange means it's looking for the mixer; red explains a problem
  (for example, another app is using the COM port).
- **Knob cards**: one per knob, in the same order as your real mixer.
  - The **pin badge** (A3, A0…) shows which Arduino pin the knob is wired to.
  - The **ring** shows how far the knob is turned, live, in each knob's own colour.
  - The **name** and **what it controls** are written under the ring.
  - **MUTED** appears in red when a button has muted that knob.
- **Buttons**: every button on your mixer, with what a *press* and a *hold* do. A card **lights up blue** while
  you press the real button.
- **Calibrate**, **Mixer screen** and **Settings** are at the top right.
- **Closing the window keeps it running in the system tray.** Click the tray icon to open it again;
  right-click it → *Quit* to close it fully.

---

## 2. Setting up a knob

Click any knob card (or **Edit**) to choose what it controls. A knob can control **several things at once**.

| Playing now | System | Devices |
|---|---|---|
| ![](docs/knob-editor.png) | ![](docs/knob-editor-system.png) | ![](docs/knob-editor-devices.png) |

- **Name**: what the card shows (for example *Music*, *Game*, *Chat*).
- **This knob controls**: everything this knob changes. Press the red **−** to remove one.
- **Add** tabs:
  - **Playing now**: apps that are making sound right now. Click one to add it.
  - **Popular**: Chrome, Edge, Firefox, Spotify, Discord, Teams, Zoom, Steam, OBS, WhatsApp and more.
  - **System**:
    | Target | What it does |
    |---|---|
    | Master volume | Your whole PC's volume |
    | Microphone | Your mic's input level |
    | Everything else | Every app that isn't on another knob |
    | Active window | Whichever app you're using right now |
    | System sounds | Windows alerts and notification sounds |
    | Screen brightness | All monitors that support it, including external ones (DDC/CI) |
  - **Devices**: a specific **speaker, headset or microphone**, for example one knob for your headset and
    another for your speakers.
  - **Other**: type any program name, such as `valorant.exe` (Task Manager → Details shows the name).
- App volume works **on whichever device the app is playing through**, not just the Windows default.

---

## 3. Arranging the knobs

**Drag a knob card left or right** so the order on screen matches the real knobs on your mixer.
The order is saved, and **the bars on the mixer's OLED follow the same order**.

---

## 4. Calibration

![Calibration](docs/calibrate.png)

Cheap potentiometers often stop at 2% or 98% instead of 0 and 100. Calibration fixes that:

1. Click **Calibrate** at the top right.
2. Turn **every knob all the way down** → **Set 0%**.
3. Turn **every knob all the way up** → **Set 100%**.

You'll see each pin's live reading (0–1023) while you do it. Afterwards every knob reaches **exactly 0% and 100%**.
A knob that's wired backwards is fixed by this too. **Reset to default** undoes it.

Even without calibrating, the last few percent at each end snap to 0 and 100.

---

## 5. Mixer buttons

![Button editor](docs/button-editor.png)

Wire a button between any pin from **D2 to D12** and **GND**, then just **press it**. It appears in the app by
itself with its pin (for example *D3*). Click its card to choose what it does:

- **When pressed**: a quick tap.
- **When held**: hold it for more than 0.6 s. Each button can do two different things.

| Action | What it does |
|---|---|
| Mute / unmute microphone | Toggles your mic |
| Mute / unmute speakers | Toggles the master volume |
| Mute / unmute system sounds | Silences Windows alerts |
| Mute / unmute a knob | Mutes everything on one knob (the card shows **MUTED**) |
| Play / pause, Next track, Previous track | Media keys, which work with Spotify, YouTube and so on |
| Keyboard shortcut | Click the box and press any shortcut, such as `Ctrl+Shift+M` for Teams mute |
| Open an app or website | Pick an `.exe` or type a web address |
| Switch output (speaker / headphone) | Tick the outputs to cycle; each press switches Windows to the next one |
| Forget this button | Removes it from the list |

The **Switch output** action is handy if you swap between speakers and a headset: tick both, and each press
jumps to the next (Speakers → Headphones → Speakers). A popup shows which one is now active.
*Note: Windows can't play out of two devices at once, so this switches between them, it doesn't merge them.*

> ⚠ Don't wire buttons to **D0 or D1**. Those are the USB pins the PC uses to talk to the Nano.

---

## 6. Volume popup

| Floating (light) | Floating (dark) | Button feedback |
|---|---|---|
| ![](docs/popup-volume.png) | ![](docs/popup-dark.png) | ![](docs/popup-mic-muted.png) |

Choose in **Settings → Volume popup**:

- **Windows**: turning the knob that controls *Master volume* shows **the normal Windows volume popup**, just
  like the keyboard volume keys.
- **Floating**: a clean popup at the bottom of the screen for **every knob**, showing its name, icon, level and
  colour. It also confirms button actions such as *Microphone muted* or *Play / pause*.
- **Off**: no popup.

---

## 7. The mixer's screen (OLED) and GIFs

| Start-up | Knob bars | Button pressed |
|---|---|---|
| ![](docs/oled-intro.png) | ![](docs/oled-bars.png) | ![](docs/oled-button.png) |

The 128×64 OLED on the mixer shows:

- **Start-up:** a twinkling **NANARI** intro.
- **Bars:** one bar per knob with its percentage, in the same order as the app.
- **Button feedback:** a little *BTN D3* label when you press a button.
- **Sleep:** after **5 seconds** without touching anything, it plays a **GIF**, or turns off if you don't use one.
  Turning a knob (a real turn, not jitter) or pressing a button wakes it straight away.

![Mixer screen](docs/mixer-screen.png)

Click **Mixer screen** in the app:

- **Choose GIF…**: any GIF, or a still picture (PNG/JPG). The preview shows **exactly how it will look** on
  the black-and-white screen.
- **Play when the mixer is asleep**: switch the GIF on or off.
- **Look**: *Smooth* keeps shading (dithered); *Sharp* is pure black and white.
- **Size**: *Fit* shows the whole picture; *Fill* crops it to fill the screen.
- **Invert colors**.
- **Show on mixer now**: plays it immediately, so you don't have to wait 5 seconds.
- The status line tells you whether the mixer's sketch is up to date and how many frames per second are playing.

### Store the GIF on the mixer itself

The GIF can be **saved into the Nano's own memory**, so it plays **even when the PC app is closed**.

| | The Nano has | The GIF uses |
|---|---|---|
| RAM | 2 KB (the screen already uses 1 KB) | **Nothing extra.** Frames unpack straight into the screen buffer |
| Flash | ~30 KB (the sketch uses ~19 KB) | The free space, usually **~11 KB** |
| One raw frame | 128 × 64 = 1,024 bytes | Typically **100–400 bytes** after compression |

The app **compresses** each frame: repeated bytes are stored once, and most frames store only what changed
since the previous one. If it still doesn't fit, it keeps every 2nd or 3rd frame and makes each one last
longer, so **the animation plays at the same speed**. The **Store on the mixer** box shows the frames, flash used,
speed and RAM before you save.

1. Choose your GIF → **Save to Arduino sketch…**. The first time, pick the `deej_studio_mixer.ino` you upload from.
   This writes `sleep_gif.h` next to it.
2. Quit deej Studio, then upload the sketch in the Arduino IDE.
3. The IDE prints *"Sketch uses X bytes … Maximum is Y"*. Set **Free space on the Nano** to Y − X for the
   most frames. If it says *too big*, lower that number and save again.

**Clear mixer GIF** removes it. Order of priority when the mixer sleeps:
**stored GIF → GIF streamed from the app → screen off.**

---

## 8. Audio devices (headset / speakers / mic)

In **Settings → Audio devices**:

- **Master volume**: which speaker or headset the *Master* knob controls, or **Windows default** to follow
  whatever Windows is using.
- **Microphone**: which mic the *Microphone* knob and the mute button control.

To give a headset and speakers **their own knobs**, edit a knob → **Devices** tab.

---

## 9. Settings

![Settings](docs/settings.png)

| Setting | What it does |
|---|---|
| **Port** | *Automatic* finds the Nano (CH340, FTDI, original Arduino). Or pick a COM port |
| **Speed** | *Automatic* tries 250000, 115200 and 9600 baud, so it also works with the original deej sketch |
| **Audio devices** | See [section 8](#8-audio-devices-headset--speakers--mic) |
| **Calibrate** | See [section 4](#4-calibration) |
| **Reverse direction** | If turning right makes it quieter |
| **Smoothing** | Low / Medium / High. Stops jitter while a knob is still; turning always reacts instantly |
| **Volume popup** | Off / Windows / Floating. See [section 6](#6-volume-popup) |
| **Appearance** | System / Light / Dark |
| **Open at login** | Starts quietly in the tray when Windows starts |
| **Updates** | Checks GitHub for a newer version. If there is one, a banner appears at the top with **Update now**, which downloads and runs the new installer (keeps your settings). Or click **Check now** here anytime |

Settings are saved automatically to `%USERPROFILE%\.deej_studio\config.json`.

---

## 10. Light and dark mode

![Dark mode](docs/screenshot-dark.png)

**Settings → Appearance**: *System* follows Windows, or force *Light* or *Dark*. The title bar, popups and
every window switch together.

---

## 11. Hardware and wiring

| Part | Connection |
|---|---|
| Arduino Nano (ATmega328P) | USB to the PC |
| 5 × potentiometer (10 kΩ linear) | Middle pin → **A0, A1, A2, A3, A7**; outer pins → 5V and GND |
| SSD1306 128×64 OLED, I2C, address 0x3C | SDA → **A4**, SCL → **A5**, VCC → 5V, GND → GND |
| Buttons (optional, up to 11) | Between any of **D2–D12** and **GND**. No resistor needed (internal pull-up) |

Messages between the Nano and the app (250000 baud):

| From | Message | Meaning |
|---|---|---|
| Nano | `512\|1023\|0\|300\|800` | Knob readings (0–1023) |
| Nano | `B3:1` / `B3:0` | Button on D3 pressed / released |
| Nano | `N` | Asleep, send the next GIF frame |
| App | `O3,0,4,1,2` | Order of the bars on the OLED (saved in the Nano) |
| App | `L1` / `G1` | Stored GIF on / GIF streaming on |

---

## 12. Uploading the Arduino sketch

1. Install the [Arduino IDE](https://www.arduino.cc/en/software). In *Library Manager*, install
   **Adafruit SSD1306** and **Adafruit GFX Library**.
2. **Quit deej Studio** (tray → Quit) so the COM port is free.
3. Open `deej_studio_mixer/deej_studio_mixer.ino`, choose *Board: Arduino Nano* and your port, and click **Upload**.
4. Unplug and replug the mixer. You should see the **NANARI** intro.

To change the default bar order in the sketch itself, edit `barOrder` near the top
(0 = A0, 1 = A1, 2 = A2, 3 = A3, 4 = A7). While the app runs, it sends its own order.

The original [deej](https://github.com/omriharel/deej) sketch also works for the knobs; buttons and the GIF need this one.

---

## 13. Building from source

| Want to… | Do this |
|---|---|
| Run it from source | Install Python 3.10+, then double-click **`Install deej Studio.bat`** (packages + desktop shortcut) |
| See errors | **`Troubleshoot.bat`** runs it with a console window |
| Build the installer on your PC | **`Build installer.bat`**, which creates `installer\Output\deej Studio Setup.exe` |
| Build it on GitHub | Create a release with a new tag (e.g. `v2.1`). GitHub Actions builds the installer and attaches it |

Built with Python, PyQt6, pycaw, pyserial, Pillow, screen-brightness-control, PyInstaller and Inno Setup.

---

## 14. Troubleshooting

| Problem | Fix |
|---|---|
| *"COM3 is being used by another app"* | Close `deej.exe`, the Arduino IDE Serial Monitor, or anything else using the port |
| *"Found COM3, but no knob readings"* | The sketch isn't uploaded, or it uses an unusual speed. Upload `deej_studio_mixer.ino` |
| No NANARI at start-up / GIF doesn't play | The Nano has an old sketch. *Mixer screen* says if it's out of date. Upload again |
| Stored GIF doesn't play | Check *Play when the mixer is asleep* is on, and that you uploaded from the folder where `sleep_gif.h` was saved |
| Knob doesn't reach 0% or 100% | Use **Calibrate** |
| Turning right makes it quieter | **Settings → Reverse direction**, or calibrate |
| App volume doesn't change | Make sure the app is playing sound, and check its name under *Playing now* |
| Windows popup doesn't appear | Use **Settings → Volume popup → Floating** |

Error log: `%USERPROFILE%\.deej_studio\log.txt`

---

## Credits

Inspired by [deej](https://github.com/omriharel/deej) by Omri Harel. deej Studio is a separate app with its own
Arduino sketch, and it also understands deej's knob protocol.
