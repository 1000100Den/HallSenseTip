// HallSenseTip: TMAG5273 variant check (INS-20261224-01 A-4)
// Board: ESP32-S3 SuperMini (S3-5). Arduino-ESP32 core.
// Wiring (confirm module silkscreen/manual first):
//   module VCC -> 3.3V  (NEVER 5V: TMAG5273 VCC range is 1.7-3.6V)
//   module GND -> GND
//   module SDA -> GPIO8
//   module SCL -> GPIO9
// Reads DEVICE_ID (0x0D) VER bits [1:0]: 1 = x1 (+-40/+-80 mT),
// 2 = x2 (+-133/+-266 mT). TI datasheet SLYS045B section 8.1.14.
// Also reads MANUFACTURER_ID (0x0E=0x49, 0x0F=0x54) as a sanity check.
// Repeats every 5 s so modules can be swapped without reset.

#include <Wire.h>

static const int PIN_SDA = 8;
static const int PIN_SCL = 9;
static const uint8_t ADDR_A = 0x35;  // TMAG5273A
static const uint8_t ADDR_B = 0x22;  // TMAG5273B (not expected)

static bool readRegs(uint8_t addr, uint8_t reg, uint8_t *buf, size_t len) {
  Wire.beginTransmission(addr);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(addr, len) != len) return false;
  for (size_t i = 0; i < len; i++) buf[i] = Wire.read();
  return true;
}

static void checkAddr(uint8_t addr) {
  uint8_t id[3];
  Serial.printf("[check] addr 0x%02X: ", addr);
  if (!readRegs(addr, 0x0D, id, 3)) {
    Serial.println("no response");
    return;
  }
  uint8_t ver = id[0] & 0x03;
  Serial.printf("DEVICE_ID=0x%02X VER=%u MFR=0x%02X 0x%02X -> ",
                id[0], ver, id[1], id[2]);
  if (ver == 1) Serial.println("x1 (+-40/+-80 mT) PoC suitable");
  else if (ver == 2) Serial.println("x2 (+-133/+-266 mT) not suitable");
  else Serial.println("unknown VER");
  if (id[1] != 0x49 || id[2] != 0x54)
    Serial.println("[warn] MANUFACTURER_ID mismatch (expected 0x49 0x54)");
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("=== HallSenseTip TMAG5273 variant check v1 ===");
  Serial.printf("SDA=GPIO%d SCL=GPIO%d, module VCC must be 3.3V\n",
                PIN_SDA, PIN_SCL);
  Wire.begin(PIN_SDA, PIN_SCL);
  Wire.setClock(100000);
}

void loop() {
  checkAddr(ADDR_A);
  checkAddr(ADDR_B);
  Serial.println("[check] swap module if needed; repeating in 5s");
  delay(5000);
}
