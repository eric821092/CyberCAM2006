// CyberCAM DMS 震動手環：K230 偵測到疲勞時以 BLE 寫入警示等級，
// ESP32 依等級分段震動並同步嗶聲。
// 適用 Arduino-ESP32 core 4.x（新版 BLE API），板子：ESP32-C3
//
// BLE 協定（寫入 CMD 特徵值，第一個位元組）：
//   0 = 停止   1 = WARNING（提醒）   2 = DANGER（危險）   9 = 測試
#include <Arduino.h>
#include <BLE.h>

// ===== 依接線修改 =====
const int  MOTOR_PIN      = 3;     // 震動馬達（經電晶體/MOS 驅動）
const int  BUZZER_PIN     = 4;     // 蜂鳴器
const bool PASSIVE_BUZZER = true;  // 無源蜂鳴器 = true（PWM 發聲），有源 = false
const int  BEEP_FREQ      = 2700;  // 提醒頻率 Hz
const int  DANGER_FREQ    = 3200;  // 危險頻率 Hz（較尖銳）
// ======================

const char* DEVICE_NAME = "CyberCAM-DMS-Band";
static const BLEUUID SERVICE_UUID("6e400001-b5a3-f393-e0a9-e50e24dcca9e");
static const BLEUUID CMD_UUID("6e400002-b5a3-f393-e0a9-e50e24dcca9e");

// 每段 = {開 ms, 關 ms}；以非阻塞方式播放，新指令可隨時中斷舊的。
struct Step { uint16_t onMs; uint16_t offMs; };

// WARNING：短-短-短
const Step WARNING_PATTERN[] = {{200, 150}, {200, 150}, {200, 600}};
// DANGER：三組「急促四連震」，組間停頓，約 2.5 秒
const Step DANGER_PATTERN[] = {
  {120, 80}, {120, 80}, {120, 80}, {120, 350},
  {120, 80}, {120, 80}, {120, 80}, {120, 350},
  {120, 80}, {120, 80}, {120, 80}, {400, 200},
};
const Step CONNECT_PATTERN[]    = {{80, 80}, {80, 0}};
const Step DISCONNECT_PATTERN[] = {{500, 0}};
const Step TEST_PATTERN[]       = {{150, 150}, {150, 0}};

const Step* pattern = nullptr;
int patternLen = 0, stepIndex = 0, toneFreq = BEEP_FREQ;
bool phaseOn = false;
uint32_t phaseEnd = 0;

// BLE 物件為參考計數的 handle，必須保持全域，否則 setup() 結束後服務會被釋放。
BLEServer server;
BLEService svc;
BLECharacteristic cmdChr;

volatile int pendingCmd = -1;     // 來自 BLE 回呼，於 loop 處理
volatile bool pendingConnect = false, pendingDisconnect = false;

void outputs(bool on) {
  digitalWrite(MOTOR_PIN, on ? HIGH : LOW);
  if (PASSIVE_BUZZER) ledcWriteTone(BUZZER_PIN, on ? toneFreq : 0);
  else digitalWrite(BUZZER_PIN, on ? HIGH : LOW);
}

void play(const Step* p, int len, int freq) {
  pattern = p; patternLen = len; stepIndex = 0; toneFreq = freq;
  phaseOn = true; phaseEnd = millis() + p[0].onMs;
  outputs(true);
}

void stopAll() { pattern = nullptr; outputs(false); }

void tick() {
  if (!pattern || (int32_t)(millis() - phaseEnd) < 0) return;
  if (phaseOn) {
    phaseOn = false; outputs(false);
    phaseEnd = millis() + pattern[stepIndex].offMs;
  } else if (++stepIndex < patternLen) {
    phaseOn = true; outputs(true);
    phaseEnd = millis() + pattern[stepIndex].onMs;
  } else {
    stopAll();
  }
}

#define PLAY(p, f) play(p, sizeof(p) / sizeof(p[0]), f)

void setup() {
  Serial.begin(115200);
  pinMode(MOTOR_PIN, OUTPUT);
  if (PASSIVE_BUZZER) ledcAttach(BUZZER_PIN, BEEP_FREQ, 8);
  else pinMode(BUZZER_PIN, OUTPUT);
  outputs(false);

  BLE.begin(DEVICE_NAME);
  server = BLE.createServer();
  server.onConnect([](BLEServer, const BLEConnInfo &) { pendingConnect = true; });
  server.onDisconnect([](BLEServer, const BLEConnInfo &, uint8_t) { pendingDisconnect = true; });
  svc = server.createService(SERVICE_UUID);
  cmdChr = svc.createCharacteristic(
      CMD_UUID, BLEProperty::Write | BLEProperty::WriteNR, BLEPermission::WriteOpen);
  cmdChr.onWrite([](BLECharacteristic c, const BLEConnInfo &) {
    size_t n = 0;
    const uint8_t *data = c.getValue(&n);
    pendingCmd = (n && data) ? data[0] : 9;
  });
  BTStatus st = server.start();
  Serial.printf("GATT server start: %s\n", st.toString());
  BLEAdvertising adv = BLE.getAdvertising();
  adv.addServiceUUID(SERVICE_UUID);
  adv.start();
  Serial.println("廣播中：CyberCAM-DMS-Band");
  PLAY(CONNECT_PATTERN, BEEP_FREQ);
}

void loop() {
  if (pendingConnect) { pendingConnect = false; Serial.println("K230 已連線"); PLAY(CONNECT_PATTERN, BEEP_FREQ); }
  if (pendingDisconnect) {
    pendingDisconnect = false; Serial.println("已斷線，重新廣播");
    PLAY(DISCONNECT_PATTERN, BEEP_FREQ);
    BLE.startAdvertising();
  }
  int c = pendingCmd;
  if (c >= 0) {
    pendingCmd = -1;
    Serial.printf("指令 %d\n", c);
    if (c == 0) stopAll();
    else if (c == 1) PLAY(WARNING_PATTERN, BEEP_FREQ);
    else if (c == 2) PLAY(DANGER_PATTERN, DANGER_FREQ);
    else PLAY(TEST_PATTERN, BEEP_FREQ);
  }
  tick();
  delay(5);
}
