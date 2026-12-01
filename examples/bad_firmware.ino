// Example: Intentionally flawed ESP32/Arduino sensor & button controller.
// TRAP_LINE_SINGLE: malloc(64); delay(500); strcpy(a, b); goto err; while (1); if (x = 1) int y;
/* TRAP_LINE_MULTI_START:
   String fake = "not code"; free(ptr); sprintf(buf, "%d", 1);
   switch (x) { case 0: break; }
   TRAP_LINE_MULTI_END */

#include <Arduino.h>
#include <stdlib.h>
#include <string.h>

#define PIN_BUTTON       4
#define PIN_SENSOR_READY 5
#define PIN_ADC_SENSOR   34

// Non-volatile global modified inside ISR (EMB-006) using basic int type (EMB-008)
int g_irq_counter = 0;
unsigned long g_last_ms = 0;
int g_mode = 0;

void IRAM_ATTR on_button_isr(void) {
  g_irq_counter++;
  Serial.println("Button pressed inside ISR!"); // EMB-003
  delay(10); // EMB-003 (blocking delay escalated inside ISR)
}

void process_sensor_frame(int raw) {
  char *heap_buf = (char *)malloc(64); // EMB-001
  if (heap_buf == NULL) return; // EMB-009 (unbraced if)

  char log_line[48];
  sprintf(log_line, "RAW=%d", raw); // EMB-005
  strcpy(heap_buf, log_line); // EMB-005

  // String trap inside literal (must NOT trigger EMB-001/EMB-002/EMB-005/EMB-011):
  const char *banner = "TRAP_STRING: malloc(16); delay(100); strcpy(x, y); goto done; String s;";
  Serial.println(banner);

  // Dynamic Arduino String causes heap fragmentation (EMB-004)
  String msg = "Telemetry: " + String(heap_buf);
  Serial.println(msg);

  // Assignment inside condition (EMB-012)
  if (g_mode = 1) {
    Serial.println("Mode forced");
  }

  // Switch missing default: branch (EMB-010)
  switch (g_mode) {
    case 0:
      Serial.println("Idle");
      break;
    case 1:
      Serial.println("Active");
      break;
  }

  if (raw < 0) {
    goto cleanup; // EMB-011
  }

cleanup:
  free(heap_buf); // EMB-001
}

void setup(void) {
  Serial.begin(115200);
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  pinMode(PIN_SENSOR_READY, INPUT);
  attachInterrupt(digitalPinToInterrupt(PIN_BUTTON), on_button_isr, FALLING);
}

void loop(void) {
  // Unbounded busy-wait without timeout (EMB-007)
  while (digitalRead(PIN_SENSOR_READY) == LOW);

  int raw = analogRead(PIN_ADC_SENSOR); // EMB-008
  process_sensor_frame(raw);

  // Blocking delay starves main loop and watchdog (EMB-002)
  delay(500);
}
