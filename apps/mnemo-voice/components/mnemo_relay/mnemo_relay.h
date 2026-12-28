#pragma once

#include "esphome/components/microphone/microphone_source.h"
#include "esphome/components/speaker/speaker.h"
#include "esphome/core/automation.h"
#include "esphome/core/component.h"

#include <esp_http_client.h>

#include <atomic>
#include <string>

namespace esphome::mnemo_relay {

/// A byte buffer in PSRAM that grows as needed.
class Blob {
 public:
  ~Blob() { this->clear(); }
  bool reserve(size_t size);
  bool append(const void *data, size_t length);
  void clear();
  uint8_t *data{nullptr};
  size_t size{0}, capacity{0};
};

class MnemoRelay : public Component {
 public:
  void setup() override;
  void loop() override;
  void dump_config() override;
  // Before improv_serial, because this loop reads the USB console for both.
  float get_setup_priority() const override { return setup_priority::HARDWARE; }

  void set_source(microphone::MicrophoneSource *source) { this->source_ = source; }
  void set_speaker(speaker::Speaker *speaker) { this->speaker_ = speaker; }

  bool configured() const { return !this->url_.empty() && !this->token_.empty() && this->have_key_; }
  bool busy() const { return this->state_ != IDLE; }
  bool working() const { return this->state_ == WORKING; }  ///< the question is on its way
  bool start();  ///< listen now; a running answer is cut short. False while a question is on its way.
  void stop();

  // Setup over USB and on the setup page. "" = saved, the device restarts; else what is wrong.
  std::string save_network(const std::string &ssid, const std::string &password, bool home);
  std::string forget_networks();
  std::string save_access(std::string url, const std::string &token, const std::string &key);
  std::string save_code(const std::string &code);  ///< base64("address|token|key"), all three in one
  int extra_networks() const;

  Trigger<> *get_on_thinking() { return &this->on_thinking_; }
  Trigger<std::string> *get_on_text() { return &this->on_text_; }
  Trigger<> *get_on_reply() { return &this->on_reply_; }
  Trigger<std::string> *get_on_error() { return &this->on_error_; }
  Trigger<> *get_on_end() { return &this->on_end_; }

 protected:
  enum State : uint8_t { IDLE, LISTENING, WORKING, PLAYING, DRAINING };

  // microphone task
  void capture_(const uint8_t *data, size_t length);
  // upload task
  static void work_task(void *param);
  std::string work_();
  bool encode_(Blob &wav);
  bool seal_(const Blob &plain, Blob &body);
  std::string post_(const Blob &body, std::string &id);
  std::string fetch_(const std::string &id, Blob &answer);
  int request_(const std::string &path, const Blob *body);
  bool unseal_(Blob &reply, Blob &plain);
  static esp_err_t on_http(esp_http_client_event_t *event);
  // main loop
  void finish_listening_();
  void work_done_();
  void play_();
  void end_(const std::string &error);
  void find_sound_();
  void add_networks_();
  void console_();
  void restart_soon_();
  std::string command_(const std::string &line);

  microphone::MicrophoneSource *source_{nullptr};
  speaker::Speaker *speaker_{nullptr};

  std::string url_, token_;
  uint8_t key_[32];
  bool have_key_{false};

  State state_{IDLE};
  uint32_t since_{0};

  // Written by the microphone task while listening_, read afterwards.
  int16_t *pcm_{nullptr};
  std::atomic<bool> listening_{false};
  std::atomic<uint32_t> samples_{0}, speech_frames_{0}, last_speech_{0};
  float floor_{100.0f};
  uint64_t frame_sum_{0};
  uint32_t frame_n_{0};

  std::atomic<bool> work_ready_{false}, cancelled_{false};
  std::string work_error_, question_, reply_text_;
  esp_http_client_handle_t client_{nullptr};
  Blob http_;  // body of the last HTTP answer
  Blob sound_;
  size_t sound_pos_{0}, sound_end_{0}, sound_block_{0};
  int16_t out_[2048];
  size_t out_pos_{0}, out_bytes_{0};

  std::string line_;
  bool networks_added_{false};

  Trigger<> on_thinking_, on_reply_, on_end_;
  Trigger<std::string> on_text_, on_error_;
};

}  // namespace esphome::mnemo_relay
