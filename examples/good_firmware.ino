// Production-grade ESP32/Arduino sensor & button controller.
// Refactored to eliminate malloc(), delay(), String, strcpy(), goto, and ISR blocking.
/* Design notes:
   - Replaces dynamic heap allocation (no malloc/free) with a static SPSC ring buffer.
   - Replaces blocking delay() with wrap-around-safe millis() scheduling.
   - Replaces unbounded strcpy()/sprintf() with bounded snprintf() and fixed buffers.
   - Replaces goto cleanup with structured early returns and a switch with default:.
*/

#include <Arduino.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#define PIN_BUTTON                4U
#define PIN_SENSOR_READY          5U
#define PIN_ADC_SENSOR            34U

#define SAMPLE_INTERVAL_MS        500U
#define SENSOR_READY_TIMEOUT_MS   20U
#define SAMPLE_RING_CAP           16U
#define TELEMETRY_BUF_LEN         64U

typedef enum {
  CTRL_MODE_IDLE = 0U,
  CTRL_MODE_ACTIVE = 1U,
  CTRL_MODE_FAULT = 2U
} ctrl_mode_t;

typedef struct {
  uint16_t samples[SAMPLE_RING_CAP];
  volatile uint8_t head;
  volatile uint8_t tail;
} sample_ring_t;

static volatile bool g_button_irq_pending = false;
static volatile uint32_t g_irq_edge_count = 0U;
static sample_ring_t g_sample_ring = {{0U}, 0U, 0U};
static ctrl_mode_t g_mode = CTRL_MODE_IDLE;
static uint32_t g_last_sample_ms = 0U;

static void watchdog_heartbeat_kick(void) {
  /* Hook for platform watchdog feed (e.g., esp_task_wdt_reset()) */
}

void IRAM_ATTR on_button_isr(void) {
  g_button_irq_pending = true;
  g_irq_edge_count = g_irq_edge_count + 1U;
}

static bool ring_push(sample_ring_t *ring, uint16_t value) {
  uint8_t next = (uint8_t)((ring->head + 1U) & (SAMPLE_RING_CAP - 1U));
  if (next == ring->tail) {
    return false;
  }
  ring->samples[ring->head] = value;
  ring->head = next;
  return true;
}

static bool ring_pop(sample_ring_t *ring, uint16_t *out_value) {
  if (ring->head == ring->tail) {
    return false;
  }
  *out_value = ring->samples[ring->tail];
  ring->tail = (uint8_t)((ring->tail + 1U) & (SAMPLE_RING_CAP - 1U));
  return true;
}

static bool wait_sensor_ready_bounded(uint32_t timeout_ms) {
  uint32_t start_ms = (uint32_t)millis();
  while ((digitalRead(PIN_SENSOR_READY) == LOW) &&
         ((uint32_t)((uint32_t)millis() - start_ms) < timeout_ms)) {
    /* Bounded wait; yields CPU in RTOS builds if needed */
  }
  return (digitalRead(PIN_SENSOR_READY) == HIGH);
}

static void emit_telemetry(uint16_t raw_sample, uint32_t irq_snapshot) {
  char frame[TELEMETRY_BUF_LEN];
  uint32_t sample_u32 = (uint32_t)raw_sample;
  int32_t written = (int32_t)snprintf(
      frame,
      sizeof(frame),
      "MODE=%u RAW=%lu IRQS=%lu",
      (uint8_t)g_mode,
      sample_u32,
      irq_snapshot);
  if ((written < 0) || ((size_t)written >= sizeof(frame))) {
    frame[sizeof(frame) - 1U] = '\0';
  }
  Serial.println(frame);
}

static void handle_button_event(void) {
  if (!g_button_irq_pending) {
    return;
  }
  g_button_irq_pending = false;

  switch (g_mode) {
    case CTRL_MODE_IDLE:
      g_mode = CTRL_MODE_ACTIVE;
      break;
    case CTRL_MODE_ACTIVE:
      g_mode = CTRL_MODE_IDLE;
      break;
    case CTRL_MODE_FAULT:
      g_mode = CTRL_MODE_IDLE;
      break;
    default:
      g_mode = CTRL_MODE_FAULT;
      break;
  }
}

void setup(void) {
  Serial.begin(115200U);
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  pinMode(PIN_SENSOR_READY, INPUT);
  attachInterrupt(digitalPinToInterrupt(PIN_BUTTON), on_button_isr, FALLING);
  g_last_sample_ms = (uint32_t)millis();
}

void loop(void) {
  handle_button_event();

  uint32_t now_ms = (uint32_t)millis();
  if ((uint32_t)(now_ms - g_last_sample_ms) >= SAMPLE_INTERVAL_MS) {
    g_last_sample_ms = now_ms;

    if (wait_sensor_ready_bounded(SENSOR_READY_TIMEOUT_MS)) {
      uint16_t raw = (uint16_t)analogRead(PIN_ADC_SENSOR);
      if (!ring_push(&g_sample_ring, raw)) {
        g_mode = CTRL_MODE_FAULT;
      }
    } else {
      g_mode = CTRL_MODE_FAULT;
    }

    uint16_t queued_sample = 0U;
    if (ring_pop(&g_sample_ring, &queued_sample)) {
      uint32_t irq_snapshot = g_irq_edge_count;
      emit_telemetry(queued_sample, irq_snapshot);
    }
  }

  watchdog_heartbeat_kick();
}
