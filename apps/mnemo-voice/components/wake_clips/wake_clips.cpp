#include "wake_clips.h"

#include "esphome/core/log.h"

#include <esp_heap_caps.h>
#include <esp_http_client.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

#include <algorithm>
#include <cstring>

namespace esphome::wake_clips {

static const char *const TAG = "wake_clips";

void WakeClips::setup() {
  if (this->url_.empty())
    return;
  this->ring_ = static_cast<uint8_t *>(heap_caps_malloc(this->ring_size_, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
  this->clip_ =
      static_cast<uint8_t *>(heap_caps_malloc(WAV_HEADER + this->ring_size_, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
  if (this->ring_ == nullptr || this->clip_ == nullptr) {
    ESP_LOGE(TAG, "Not enough PSRAM");
    this->mark_failed();
    return;
  }
  this->source_->add_data_callback([this](const microphone::AudioCapture &capture) {
    this->write_(capture.data.data(), capture.data.size());
  });
}

void WakeClips::dump_config() {
  ESP_LOGCONFIG(TAG, "Wake clips: %s, %u ms", this->url_.empty() ? "off (no address)" : "on",
                (unsigned) (this->ring_size_ / BYTES_PER_MS));
}

// Runs in the microphone task.
void WakeClips::write_(const uint8_t *data, size_t length) {
  LockGuard guard(this->lock_);
  while (length > 0) {
    size_t part = std::min(length, this->ring_size_ - this->head_);
    memcpy(this->ring_ + this->head_, data, part);
    this->head_ += part;
    if (this->head_ == this->ring_size_) {
      this->head_ = 0;
      this->filled_ = true;
    }
    data += part;
    length -= part;
  }
}

void WakeClips::snapshot() {
  this->have_clip_ = false;
  if (this->clip_ == nullptr || this->uploading_)
    return;
  {
    LockGuard guard(this->lock_);
    if (!this->filled_)
      return;
    size_t tail = this->ring_size_ - this->head_;
    memcpy(this->clip_ + WAV_HEADER, this->ring_ + this->head_, tail);
    memcpy(this->clip_ + WAV_HEADER + tail, this->ring_, this->head_);
  }
  auto put32 = [this](size_t at, uint32_t v) { memcpy(this->clip_ + at, &v, 4); };
  auto put16 = [this](size_t at, uint16_t v) { memcpy(this->clip_ + at, &v, 2); };
  memcpy(this->clip_, "RIFF", 4);
  put32(4, 36 + this->ring_size_);
  memcpy(this->clip_ + 8, "WAVEfmt ", 8);
  put32(16, 16);
  put16(20, 1);      // PCM
  put16(22, 1);      // mono
  put32(24, 16000);  // samples per second
  put32(28, 32000);  // bytes per second
  put16(32, 2);
  put16(34, 16);
  memcpy(this->clip_ + 36, "data", 4);
  put32(40, this->ring_size_);
  this->have_clip_ = true;
}

void WakeClips::send() {
  if (!this->have_clip_ || this->uploading_)
    return;
  this->have_clip_ = false;
  this->uploading_ = true;
  if (xTaskCreate(WakeClips::upload_task, "wake_clip", 5120, this, 1, nullptr) != pdPASS) {
    ESP_LOGW(TAG, "No memory for the upload task");
    this->uploading_ = false;
  }
}

void WakeClips::upload_task(void *param) {
  auto *self = static_cast<WakeClips *>(param);
  self->upload_();
  self->uploading_ = false;
  vTaskDelete(nullptr);
}

void WakeClips::upload_() {
  esp_http_client_config_t config = {};
  config.url = this->url_.c_str();
  config.method = HTTP_METHOD_POST;
  config.timeout_ms = 5000;
  esp_http_client_handle_t client = esp_http_client_init(&config);
  if (client == nullptr) {
    ESP_LOGW(TAG, "Upload not possible");
    return;
  }
  esp_http_client_set_header(client, "Content-Type", "audio/wav");
  esp_http_client_set_post_field(client, reinterpret_cast<const char *>(this->clip_), WAV_HEADER + this->ring_size_);
  esp_err_t err = esp_http_client_perform(client);
  int status = esp_http_client_get_status_code(client);
  if (err == ESP_OK && status == 200) {
    ESP_LOGI(TAG, "Clip stored");
  } else {
    ESP_LOGW(TAG, "Clip not stored: %s, status %d", esp_err_to_name(err), status);
  }
  esp_http_client_cleanup(client);
}

}  // namespace esphome::wake_clips
