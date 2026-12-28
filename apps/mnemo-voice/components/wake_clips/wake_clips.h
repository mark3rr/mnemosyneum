#pragma once

#include "esphome/components/microphone/microphone_source.h"
#include "esphome/core/component.h"
#include "esphome/core/helpers.h"

#include <atomic>
#include <string>

namespace esphome::wake_clips {

/// Rolling microphone buffer. snapshot() freezes the audio up to now, send() uploads that
/// clip as WAV. Without send() the clip is overwritten by the next one and never leaves the device.
class WakeClips : public Component {
 public:
  void setup() override;
  void dump_config() override;
  float get_setup_priority() const override { return setup_priority::LATE; }

  void set_source(microphone::MicrophoneSource *source) { this->source_ = source; }
  void set_url(const std::string &url) { this->url_ = url; }
  void set_duration_ms(uint32_t ms) { this->ring_size_ = ms * BYTES_PER_MS; }

  void snapshot();
  void send();
  void discard() { this->have_clip_ = false; }

 protected:
  static constexpr uint32_t BYTES_PER_MS = 32;  // 16 kHz, 16 bit, mono
  static constexpr size_t WAV_HEADER = 44;

  void write_(const uint8_t *data, size_t length);
  static void upload_task(void *param);
  void upload_();

  microphone::MicrophoneSource *source_{nullptr};
  std::string url_;
  Mutex lock_;
  uint8_t *ring_{nullptr};
  uint8_t *clip_{nullptr};
  size_t ring_size_{0};
  size_t head_{0};
  bool filled_{false};
  bool have_clip_{false};
  std::atomic<bool> uploading_{false};
};

}  // namespace esphome::wake_clips
