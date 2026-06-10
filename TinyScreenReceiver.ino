/*
  TinyScreen+ Slideshow Receiver v8
  Key fix: setBitDepth(1) enables 16-bit color — without it only 1 byte
  per pixel is sent, causing every other pixel to be black/garbage.
  Color format: BGR565 big-endian (high byte first over SPI).
*/

#include <TinyScreen.h>
#include <Wire.h>
#include <SPI.h>

TinyScreen display = TinyScreen(TinyScreenPlus);

#define SCREEN_WIDTH  96
#define SCREEN_HEIGHT 64
#define FRAME_SIZE    (SCREEN_WIDTH * SCREEN_HEIGHT * 2)
#define CHUNK_SIZE    256

#define MAGIC_0 0xDE
#define MAGIC_1 0xAD
#define MAGIC_2 0xBE
#define MAGIC_3 0xEF

uint8_t frameBuf[FRAME_SIZE];
bool lastButtonState = false;
bool handshakeDone   = false;

void flushInput() {
  unsigned long t = millis();
  while (millis() - t < 200)
    while (SerialUSB.available()) SerialUSB.read();
}

bool readExact(uint8_t* buf, uint32_t len) {
  uint32_t received = 0;
  unsigned long timeout = millis() + 8000;
  while (received < len) {
    if (millis() > timeout) return false;
    int avail = SerialUSB.available();
    if (avail > 0) {
      int toRead = min((int)(len - received), avail);
      SerialUSB.readBytes((char*)(buf + received), toRead);
      received += toRead;
    }
  }
  return true;
}

void drawFrame() {
  display.goTo(0, 0);
  display.startData();
  for (uint32_t i = 0; i < FRAME_SIZE; i += CHUNK_SIZE) {
    uint32_t chunk = min((uint32_t)CHUNK_SIZE, FRAME_SIZE - i);
    display.writeBuffer(frameBuf + i, chunk);
  }
  display.endTransfer();
}

void setup() {
  SerialUSB.begin(500000);
  while (!SerialUSB);

  display.begin();
  display.setBrightness(10);
  display.setBitDepth(1);       // ← THE FIX: enable 16-bit color mode
  display.setColorMode(TSColorModeBGR);  // BGR565 native format
  display.setFlip(true);
  display.clearScreen();
  display.setFont(thinPixel7_10ptFontInfo);
  display.fontColor(TS_16b_White, TS_16b_Black);
  display.setCursor(4, 26);
  display.print("Waiting...");
}

void loop() {
  if (!handshakeDone) {
    if (SerialUSB.available() >= 5) {
      char h[6];
      SerialUSB.readBytes(h, 5);
      h[5] = '\0';
      if (strcmp(h, "HELLO") == 0) {
        handshakeDone = true;
        flushInput();
        SerialUSB.println("READY");
        display.clearScreen();
        display.setCursor(2, 26);
        display.print("Connected!");
        delay(500);
        display.clearScreen();
      }
    }
    return;
  }

  bool btn = display.getButtons(TSButtonUpperLeft);
  if (btn && !lastButtonState) SerialUSB.println("NEXT");
  lastButtonState = btn;

  if (SerialUSB.available() < 1) return;

  uint8_t b = SerialUSB.read();
  if (b != MAGIC_0) return;

  uint8_t magic[3];
  if (!readExact(magic, 3)) { flushInput(); SerialUSB.println("ERR"); return; }
  if (magic[0] != MAGIC_1 || magic[1] != MAGIC_2 || magic[2] != MAGIC_3) {
    flushInput(); SerialUSB.println("ERR"); return;
  }

  if (!readExact(frameBuf, FRAME_SIZE)) {
    flushInput(); SerialUSB.println("ERR"); return;
  }

  uint8_t checksum_rx;
  if (!readExact(&checksum_rx, 1)) { flushInput(); SerialUSB.println("ERR"); return; }

  uint8_t checksum_calc = 0;
  for (uint32_t i = 0; i < FRAME_SIZE; i++) checksum_calc ^= frameBuf[i];
  if (checksum_calc != checksum_rx) {
    flushInput(); SerialUSB.println("ERR"); return;
  }

  drawFrame();
  SerialUSB.println("OK");
}
