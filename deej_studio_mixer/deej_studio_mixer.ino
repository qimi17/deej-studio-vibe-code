/*
  deej Studio mixer  —  Arduino Nano   (knobs + buttons, no screen)

  Knobs   : A0, A1, A2, A3, A7   ->  sends  "v|v|v|v|v"  (each 0..1023)
  Buttons : any pin from D2 to D12, wired between the pin and GND
            ->  sends  "B3:1" when the button on D3 is pressed, "B3:0" when released
            (the app finds the pins by itself — you don't set them here)

  250000 baud. The app auto-detects the speed, so you don't change anything in the app.

  !! Don't put buttons on D0 or D1. Those are the USB serial pins the PC uses
     to talk to the Nano — a button there breaks the connection (and uploads).

  No libraries needed.
*/

// ── Settings ────────────────────────────────────────────────────────────────
#define NUM_KNOBS 5
const uint8_t  KNOB_PINS[NUM_KNOBS] = {A0, A1, A2, A3, A7};

const long     BAUD              = 250000; // the app tries this first
const uint8_t  FIRST_BTN_PIN     = 2;      // buttons are looked for on D2 ...
const uint8_t  LAST_BTN_PIN      = 12;     // ... up to D12 (D13 has the on-board LED)
const int      KNOB_THRESHOLD    = 2;      // ignore tiny changes (analog noise)
const unsigned long MIN_SEND_MS  = 15;     // fastest we send knob values
const unsigned long KEEPALIVE_MS = 300;    // still send values this often when nothing moves
const unsigned long DEBOUNCE_MS  = 20;

// ── State ───────────────────────────────────────────────────────────────────
int knob[NUM_KNOBS], sent[NUM_KNOBS];
bool btnRaw[LAST_BTN_PIN + 1], btnDown[LAST_BTN_PIN + 1];
unsigned long btnChangedAt[LAST_BTN_PIN + 1];
unsigned long lastSend = 0;

// ── Setup ───────────────────────────────────────────────────────────────────
void setup() {
  Serial.begin(BAUD);
  for (uint8_t p = FIRST_BTN_PIN; p <= LAST_BTN_PIN; p++) {
    pinMode(p, INPUT_PULLUP);
    btnRaw[p] = btnDown[p] = (digitalRead(p) == LOW);   // start from the current state
    btnChangedAt[p] = 0;
  }
  for (int i = 0; i < NUM_KNOBS; i++) { knob[i] = analogRead(KNOB_PINS[i]); sent[i] = -100; }
}

// ── Loop ────────────────────────────────────────────────────────────────────
void loop() {
  unsigned long now = millis();

  // Knobs
  bool changed = false;
  for (int i = 0; i < NUM_KNOBS; i++) {
    knob[i] = analogRead(KNOB_PINS[i]);
    if (abs(knob[i] - sent[i]) >= KNOB_THRESHOLD) changed = true;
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
    }
  }
}
