/*
  deej Studio mixer  —  Arduino Nano

  Knobs    : A0, A1, A2, A3, A7   ->  sends  "v|v|v|v|v"  (0..1023)
  Buttons  : any pin from D2 to D12, wired between the pin and GND
             ->  sends  "B3:1" when the button on D3 is pressed, "B3:0" when released
             (the app finds the pins by itself — you don't need to set them here)
  Screen   : SSD1306 128x64 OLED over I2C at 0x3C (SDA = A4, SCL = A5)
             NANARI intro -> 5 bars in the same order as your knobs (left to right: A3, A0, A7, A1, A2)
             after 5 s without touching anything:
               1) plays the GIF stored in the Nano itself (sleep_gif.h, made by the app) — works without the PC
               2) otherwise plays the GIF streamed from the app
               3) otherwise turns the screen off

  Messages from the app:
     "O3,0,4,1,2"   order of the bars, left to right (knob numbers 0..4 = A0,A1,A2,A3,A7)
                    (saved in the Nano, so it's remembered without the app)
     "L1" / "L0"    stored GIF on / off (remembered in the Nano, so it stays on after the app closes)
     "G1" / "G0"    GIF streaming from the app on / off
     "S"            go to sleep now (the app's "Show on mixer now" button)
     "V"            the Nano answers "V6" + "Q<frames stored>" so the app knows what's installed
     0xA5 0x5A + 1024 bytes + 1 checksum byte   one GIF frame (sent after the Nano asks with "N")
                    a damaged frame is thrown away (the last good one stays) and the Nano asks again

  !! Don't put buttons on D0 or D1. Those are the USB serial pins the PC uses
     to talk to the Nano — a button there breaks the connection (and uploads).

  Libraries (Arduino IDE -> Tools -> Manage Libraries):
     Adafruit SSD1306, Adafruit GFX Library
*/
#include <Wire.h>
#include <EEPROM.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "sleep_gif.h"        // the stored GIF (deej Studio -> Mixer screen -> Save to Arduino sketch)
#if SLEEP_GIF_FRAMES == 0
#warning "sleep_gif.h has no GIF in it - the screen will just turn off when the mixer sleeps"
#endif

// ── Settings ────────────────────────────────────────────────────────────────
#define NUM_KNOBS 5
const uint8_t  KNOB_PINS[NUM_KNOBS] = {A0, A1, A2, A3, A7};
// Left-to-right order of the bars (index into KNOB_PINS). Your mixer: A3, A0, A7, A1, A2.
// The app overrides this with the knob order you set by dragging the cards.
uint8_t        barOrder[NUM_KNOBS]  = {3, 0, 4, 1, 2};

// 250000 is a speed the Nano makes *exactly* (115200 is ~2% off, which corrupts long GIF frames)
const long     BAUD              = 250000;
const uint8_t  FIRST_BTN_PIN     = 2;      // buttons are looked for on D2 ...
const uint8_t  LAST_BTN_PIN      = 12;     // ... up to D12 (D13 has the LED on it)
const int      KNOB_THRESHOLD    = 2;      // ignore tiny changes (noise)
const unsigned long MIN_SEND_MS  = 15;     // fastest we send knob values
const unsigned long KEEPALIVE_MS = 300;    // still send values this often when nothing moves
const unsigned long DEBOUNCE_MS  = 20;
const unsigned long DRAW_MS      = 40;     // redraw the bars at most 25 times a second
const unsigned long SLEEP_MS     = 5000;   // go to sleep (GIF or screen off) after 5 s
const unsigned long FRAME_WAIT_MS = 2500;  // no GIF frame this long? turn the screen off

const uint8_t EEPROM_MAGIC = 0x51;         // marks a saved bar order (changed, so old saved orders are ignored)

// ── State ───────────────────────────────────────────────────────────────────
Adafruit_SSD1306 display(128, 64, &Wire, -1);
bool oledOk = false, dirty = true;

enum Mode { AWAKE, GIF, LOCAL, OFF };     // GIF = streamed from the app, LOCAL = stored in the Nano
Mode mode = AWAKE;
bool gifAllowed = false;                   // app streaming allowed (set by the app with "G1")
bool localAllowed = true;                  // stored GIF allowed ("L1"/"L0", saved in EEPROM)
uint16_t gifFrame = 0;
unsigned long gifNext = 0;
unsigned long frameAskedAt = 0;

int knob[NUM_KNOBS], sent[NUM_KNOBS], drawn[NUM_KNOBS], sleepAt[NUM_KNOBS];
uint8_t wakeCount[NUM_KNOBS];
const int WAKE_THRESHOLD = 24;             // a knob must really turn (not just jitter) to wake the screen
const uint8_t WAKE_READS = 3;              // ...and stay turned for 3 readings in a row

bool btnRaw[LAST_BTN_PIN + 1], btnDown[LAST_BTN_PIN + 1];
unsigned long btnChangedAt[LAST_BTN_PIN + 1];

unsigned long lastSend = 0, lastDraw = 0, lastActivity = 0, btnLabelUntil = 0;
int lastBtnPin = -1;

char line[24]; uint8_t lineLen = 0; bool sawA5 = false;

// ── Intro ───────────────────────────────────────────────────────────────────
void intro() {
  for (int frame = 0; frame < 14; frame++) {
    display.clearDisplay();
    randomSeed(frame * 7 + 3);
    for (int s = 0; s < 22; s++) {                 // twinkling stars
      int x = random(128), y = random(64);
      display.drawPixel(x, y, SSD1306_WHITE);
      if ((s + frame) % 3 == 0) {                   // a few sparkle as little crosses
        display.drawPixel(x - 1, y, SSD1306_WHITE); display.drawPixel(x + 1, y, SSD1306_WHITE);
        display.drawPixel(x, y - 1, SSD1306_WHITE); display.drawPixel(x, y + 1, SSD1306_WHITE);
      }
    }
    display.setTextSize(2); display.setTextColor(SSD1306_WHITE);
    display.fillRect(26, 22, 76, 20, SSD1306_BLACK);
    display.setCursor(29, 25); display.print(F("NANARI"));   // 6 letters x 12 px = 72 px, centred
    display.display();
    delay(90);
  }
}

// ── Bars ────────────────────────────────────────────────────────────────────
void drawBars() {
  display.clearDisplay();
  display.setTextSize(1); display.setTextColor(SSD1306_WHITE);
  const int w = 20, gap = 6, top = 11, h = 52;
  for (int slot = 0; slot < NUM_KNOBS; slot++) {
    int k = barOrder[slot];
    int x = 2 + slot * (w + gap);
    int pct = map(knob[k], 0, 1023, 0, 100);
    int fill = map(knob[k], 0, 1023, 0, h - 4);
    int digits = pct >= 100 ? 3 : (pct >= 10 ? 2 : 1);
    display.setCursor(x + (w - digits * 6) / 2 + 1, 1);
    display.print(pct);
    display.drawRoundRect(x, top, w, h, 3, SSD1306_WHITE);
    if (fill > 0) display.fillRect(x + 2, top + h - 2 - fill, w - 4, fill, SSD1306_WHITE);
  }
  for (int i = 0; i < NUM_KNOBS; i++) drawn[i] = knob[i];
  if (millis() < btnLabelUntil && lastBtnPin >= 0) {   // show which button was pressed
    display.fillRoundRect(34, 24, 60, 18, 4, SSD1306_BLACK);
    display.drawRoundRect(34, 24, 60, 18, 4, SSD1306_WHITE);
    display.setCursor(41, 29); display.print(F("BTN D")); display.print(lastBtnPin);
  }
  display.display();
}

// ── Sleep / wake ────────────────────────────────────────────────────────────
void wake() {
  lastActivity = millis();
  if (mode != AWAKE) {
    if (oledOk && mode == OFF) display.ssd1306_command(SSD1306_DISPLAYON);
    mode = AWAKE; dirty = true;
  }
}

void screenOff() {
  if (oledOk) { display.clearDisplay(); display.display(); display.ssd1306_command(SSD1306_DISPLAYOFF); }
  mode = OFF;
}

void goToSleep() {
  for (int i = 0; i < NUM_KNOBS; i++) { sleepAt[i] = knob[i]; wakeCount[i] = 0; }   // wake only on a real turn
  if (SLEEP_GIF_FRAMES > 0 && localAllowed) { mode = LOCAL; gifFrame = 0; gifNext = millis(); }
  else if (gifAllowed) { mode = GIF; askForFrame(); }
  else screenOff();
}

// Unpack one stored frame from flash straight into the screen buffer (no extra RAM).
//   control byte c:  c & 0x80 -> repeat the next byte (c & 0x7F) + 1 times
//                    otherwise -> copy the next c + 1 bytes as they are
//   "change" frames are XORed onto the previous picture, which is still in the buffer.
void unpackFrame(uint16_t f) {
  uint8_t* buf = display.getBuffer();
  uint16_t p = pgm_read_word(&SLEEP_GIF_OFFSET[f]);
  bool change = pgm_read_byte(&SLEEP_GIF_KIND[f]);
  uint16_t n = 0;
  while (n < 1024) {
    uint8_t c = pgm_read_byte(&SLEEP_GIF_DATA[p++]);
    uint8_t count = (c & 0x7F) + 1;
    if (c & 0x80) {
      uint8_t v = pgm_read_byte(&SLEEP_GIF_DATA[p++]);
      while (count-- && n < 1024) { buf[n] = change ? (buf[n] ^ v) : v; n++; }
    } else {
      while (count-- && n < 1024) {
        uint8_t v = pgm_read_byte(&SLEEP_GIF_DATA[p++]);
        buf[n] = change ? (buf[n] ^ v) : v; n++;
      }
    }
  }
}

void askForFrame() {
  Serial.println('N');
  frameAskedAt = millis();
}

// ── Messages from the app ───────────────────────────────────────────────────
// Reads 1024 bytes straight into the screen memory, then a checksum byte.
// The OLED keeps showing the previous picture until display() is called, so a bad frame never shows.
bool readFrame() {
  uint8_t* buf = display.getBuffer();
  unsigned long t = millis();
  uint8_t sum = 0;
  int n = 0;
  while (n < 1025) {
    if (Serial.available()) {
      uint8_t b = Serial.read(); t = millis();
      if (n < 1024) { buf[n] = b; sum += b; }
      else return b == sum;                        // checksum byte
      n++;
    } else if (millis() - t > 150) {
      return false;                                // frame stopped half way
    }
  }
  return false;
}

void drainSerial() {                         // throw away the rest of a broken frame
  unsigned long t = millis();
  while (millis() - t < 30) { if (Serial.available()) { Serial.read(); t = millis(); } }
  sawA5 = false; lineLen = 0;
}

const uint8_t EEPROM_LOCAL = 6;            // where the stored-GIF on/off choice is kept

void saveLocal() { EEPROM.update(EEPROM_LOCAL, localAllowed ? 1 : 2); }
void loadLocal() { localAllowed = (EEPROM.read(EEPROM_LOCAL) != 2); }   // default: on

void saveOrder() {
  EEPROM.update(0, EEPROM_MAGIC);
  for (int i = 0; i < NUM_KNOBS; i++) EEPROM.update(1 + i, barOrder[i]);
}

void loadOrder() {
  if (EEPROM.read(0) != EEPROM_MAGIC) return;
  uint8_t o[NUM_KNOBS]; bool seen[NUM_KNOBS] = {false};
  for (int i = 0; i < NUM_KNOBS; i++) {
    o[i] = EEPROM.read(1 + i);
    if (o[i] >= NUM_KNOBS || seen[o[i]]) return;   // not a valid order — keep the default
    seen[o[i]] = true;
  }
  for (int i = 0; i < NUM_KNOBS; i++) barOrder[i] = o[i];
}

void handleLine() {
  if (lineLen == 0) return;
  // only exact commands count, so stray bytes can never be mistaken for one
  if (lineLen == 1 && line[0] == 'V') {            // which sketch is this, and is a GIF stored?
    Serial.println(F("V6"));
    Serial.print('Q'); Serial.println((int)SLEEP_GIF_FRAMES);
  } else if (lineLen == 1 && line[0] == 'S') {     // "Show on mixer now"
    if (oledOk) {
      if (mode == OFF) display.ssd1306_command(SSD1306_DISPLAYON);
      mode = AWAKE; goToSleep();
    }
  } else if (lineLen == 2 && line[0] == 'G' && (line[1] == '0' || line[1] == '1')) {   // GIF on/off
    gifAllowed = (line[1] == '1');                 // only the app's streaming — never the stored GIF
    if (!gifAllowed && mode == GIF) screenOff();
  } else if (lineLen == 2 && line[0] == 'L' && (line[1] == '0' || line[1] == '1')) {   // stored GIF on/off
    bool on = (line[1] == '1');
    if (on != localAllowed) { localAllowed = on; saveLocal(); }
    if (!on && mode == LOCAL) screenOff();
  } else if (lineLen == 2 * NUM_KNOBS && line[0] == 'O') {   // bar order, e.g. O3,0,4,1,2
    uint8_t o[NUM_KNOBS]; bool seen[NUM_KNOBS] = {false}; int count = 0;
    for (uint8_t i = 1; i < lineLen && count < NUM_KNOBS; i++) {
      char c = line[i];
      if (c >= '0' && c <= '9') {
        uint8_t v = c - '0';
        if (v >= NUM_KNOBS || seen[v]) return;
        seen[v] = true; o[count++] = v;
      }
    }
    if (count != NUM_KNOBS) return;
    bool changed = false;
    for (int i = 0; i < NUM_KNOBS; i++) { if (barOrder[i] != o[i]) changed = true; barOrder[i] = o[i]; }
    if (changed) { saveOrder(); dirty = true; }
  }
}

void readSerial() {
  while (Serial.available()) {
    int c = Serial.read();
    if (sawA5) {
      sawA5 = false;
      if (c == 0x5A) {                             // a GIF frame follows
        bool ok = readFrame();
        if (!ok) {
          drainSerial();
          Serial.println('E');                     // tell the app (shown in Mixer screen)
          if (mode == GIF) askForFrame();          // try again
          else dirty = true;
          return;
        }
        if (mode == GIF) { display.display(); askForFrame(); }
        else dirty = true;                         // awake: redraw the bars over it
        continue;
      }
    }
    if (c == 0xA5) { sawA5 = true; continue; }
    if (c == '\n') { line[lineLen] = 0; handleLine(); lineLen = 0; }
    else if (c != '\r' && lineLen < sizeof(line) - 1) line[lineLen++] = (char)c;
  }
}

// ── Setup ───────────────────────────────────────────────────────────────────
void setup() {
  Serial.begin(BAUD);
  loadOrder();
  loadLocal();

  for (uint8_t p = FIRST_BTN_PIN; p <= LAST_BTN_PIN; p++) {
    pinMode(p, INPUT_PULLUP);
    btnRaw[p] = btnDown[p] = (digitalRead(p) == LOW);   // start from the current state
    btnChangedAt[p] = 0;
  }
  for (int i = 0; i < NUM_KNOBS; i++) { knob[i] = analogRead(KNOB_PINS[i]); sent[i] = drawn[i] = -100; }

  oledOk = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  Wire.setClock(400000);                 // faster I2C = quicker screen updates
  if (oledOk) intro();
  lastActivity = millis();
}

// ── Loop ────────────────────────────────────────────────────────────────────
void loop() {
  unsigned long now = millis();
  readSerial();

  // Knobs
  bool changed = false;
  for (int i = 0; i < NUM_KNOBS; i++) {
    knob[i] = analogRead(KNOB_PINS[i]);
    if (abs(knob[i] - sent[i]) >= KNOB_THRESHOLD) changed = true;
    if (mode == AWAKE) {
      if (abs(knob[i] - drawn[i]) >= 8) { dirty = true; lastActivity = now; }
    } else if (abs(knob[i] - sleepAt[i]) >= WAKE_THRESHOLD) {
      if (++wakeCount[i] >= WAKE_READS) wake();
    } else {
      wakeCount[i] = 0;
    }
  }
  if ((changed && now - lastSend >= MIN_SEND_MS) || now - lastSend >= KEEPALIVE_MS) {
    for (int i = 0; i < NUM_KNOBS; i++) {
      Serial.print(knob[i]);
      if (i < NUM_KNOBS - 1) Serial.print('|');
      sent[i] = knob[i];
    }
    Serial.println();
    lastSend = now;
  }

  // Buttons (debounced; pressed = pin pulled to GND)
  for (uint8_t p = FIRST_BTN_PIN; p <= LAST_BTN_PIN; p++) {
    bool r = (digitalRead(p) == LOW);
    if (r != btnRaw[p]) { btnRaw[p] = r; btnChangedAt[p] = now; }
    if (r != btnDown[p] && now - btnChangedAt[p] >= DEBOUNCE_MS) {
      btnDown[p] = r;
      Serial.print('B'); Serial.print(p); Serial.print(':'); Serial.println(r ? 1 : 0);
      if (r) { lastBtnPin = p; btnLabelUntil = now + 800; }
      dirty = true; wake();
    }
  }
  if (btnLabelUntil && now >= btnLabelUntil) { btnLabelUntil = 0; dirty = true; }

  // Screen
  if (!oledOk) return;
  if (mode == AWAKE) {
    if (now - lastActivity > SLEEP_MS) {
      goToSleep();
    } else if (dirty && now - lastDraw >= DRAW_MS) {
      drawBars(); dirty = false; lastDraw = now;
    }
  } else if (mode == GIF) {
    if (now - frameAskedAt > FRAME_WAIT_MS) screenOff();   // app closed? save the screen
  } else if (mode == LOCAL) {
    if ((long)(now - gifNext) >= 0) {                      // time for the next stored frame
      if (gifFrame == 0) display.clearDisplay();           // frame 0 is always a full picture
      unpackFrame(gifFrame);
      display.display();
      gifNext = now + (unsigned long)pgm_read_byte(&SLEEP_GIF_TIME[gifFrame]) * 10UL;
      if (++gifFrame >= SLEEP_GIF_FRAMES) gifFrame = 0;
    }
  }
}
