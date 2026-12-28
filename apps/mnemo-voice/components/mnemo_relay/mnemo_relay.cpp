#include "mnemo_relay.h"

#include "flat_json.h"
#include "ima_adpcm.h"
#include "relay_ca.h"
#include "setup_page.h"

#include "esphome/components/improv_serial/improv_serial_component.h"
#include "esphome/components/logger/logger.h"
#include "esphome/components/network/util.h"
#include "esphome/components/wifi/wifi_component.h"
#include "esphome/core/application.h"
#include "esphome/core/log.h"

#include <esp_heap_caps.h>
#include <esp_random.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <nvs.h>
#include <psa/crypto.h>

#include <algorithm>
#include <cmath>
#include <cstring>
#include <vector>

namespace esphome::mnemo_relay {

static const char *const TAG = "mnemo_relay";
static const char *const NVS_SPACE = "mnemo";

static constexpr uint32_t RATE = 16000;
static constexpr uint32_t FRAME = 320;  // 20 ms
static constexpr uint32_t MAX_SAMPLES = RATE * 15;
static constexpr uint32_t MIN_SPEECH_FRAMES = 10;     // 200 ms of speech, less is a noise
static constexpr uint32_t PAUSE_SAMPLES = RATE;       // 1 s of silence ends the question
static constexpr uint32_t NOTHING_SAMPLES = RATE * 5;  // nobody spoke
static constexpr size_t MAX_REPLY = 3500000;          // the relay allows 3 MiB
static constexpr uint32_t REPLY_TIMEOUT_MS = 150000;

// --- buffers -------------------------------------------------------------------

bool Blob::reserve(size_t size) {
  if (size <= this->capacity)
    return true;
  auto *p = static_cast<uint8_t *>(heap_caps_realloc(this->data, size, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
  if (p == nullptr)
    return false;
  this->data = p;
  this->capacity = size;
  return true;
}
bool Blob::append(const void *data, size_t length) {
  if (this->size + length > this->capacity && !this->reserve(this->size + length + this->capacity / 2 + 1024))
    return false;
  memcpy(this->data + this->size, data, length);
  this->size += length;
  return true;
}
void Blob::clear() {
  heap_caps_free(this->data);
  this->data = nullptr;
  this->size = this->capacity = 0;
}

static bool append_base64(Blob &out, const uint8_t *in, size_t n) {
  static const char ABC[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  if (!out.reserve(out.size + (n + 2) / 3 * 4))
    return false;
  uint8_t *o = out.data + out.size;
  for (size_t i = 0; i < n; i += 3) {
    uint32_t v = in[i] << 16 | (i + 1 < n ? in[i + 1] << 8 : 0) | (i + 2 < n ? in[i + 2] : 0);
    *o++ = ABC[v >> 18];
    *o++ = ABC[v >> 12 & 63];
    *o++ = i + 1 < n ? ABC[v >> 6 & 63] : '=';
    *o++ = i + 2 < n ? ABC[v & 63] : '=';
  }
  out.size = o - out.data;
  return true;
}

static bool decode_base64(const std::string &in, std::string &out) {
  B64Stream b64;
  uint8_t part[3];
  out.clear();
  for (char c : in) {
    int n = b64.feed(c, part);
    out.append(reinterpret_cast<char *>(part), n);
  }
  return b64.complete();
}

// {"status": ..., "c": "<base64>"}: the sealed answer, decoded while it is read
struct Envelope : FlatJson {
  std::string status, id;
  Blob *sealed;
  B64Stream b64;
  bool in_c{false}, ok{true};
  std::string *text{nullptr};
  explicit Envelope(Blob *target) : sealed(target) {}
  void beginValue(const char *key) override {
    this->in_c = !strcmp(key, "c");
    this->text = !strcmp(key, "status") ? &this->status : !strcmp(key, "id") ? &this->id : nullptr;
  }
  void valueByte(uint8_t c) override {
    if (this->text != nullptr && this->text->size() < 40)
      *this->text += (char) c;
    if (!this->in_c || this->sealed == nullptr)
      return;
    uint8_t part[3];
    int n = this->b64.feed(c, part);
    if (n && !this->sealed->append(part, n))
      this->ok = false;
  }
};

// {"frage": ..., "antwort": ..., "privat": ..., "wav": "<base64>"}
struct Reply : FlatJson {
  std::string question, answer, error;
  Blob *sound;
  B64Stream b64;
  bool in_wav{false}, ok{true};
  std::string *text{nullptr};
  explicit Reply(Blob *target) : sound(target) {}
  void beginValue(const char *key) override {
    this->in_wav = !strcmp(key, "wav");
    this->text = !strcmp(key, "frage")     ? &this->question
                 : !strcmp(key, "antwort") ? &this->answer
                 : !strcmp(key, "fehler")  ? &this->error
                                           : nullptr;
  }
  void valueByte(uint8_t c) override {
    if (this->text != nullptr && this->text->size() < 2000)
      *this->text += (char) c;
    if (!this->in_wav)
      return;
    uint8_t part[3];
    int n = this->b64.feed(c, part);
    if (n && !this->sound->append(part, n))
      this->ok = false;
  }
};

// --- settings in NVS -----------------------------------------------------------

static std::string nvs_text(const char *key) {
  nvs_handle_t h;
  size_t n = 0;
  std::string s;
  if (nvs_open(NVS_SPACE, NVS_READONLY, &h) != ESP_OK)
    return s;
  if (nvs_get_str(h, key, nullptr, &n) == ESP_OK && n > 1) {
    s.resize(n);
    nvs_get_str(h, key, s.data(), &n);
    s.resize(n - 1);
  }
  nvs_close(h);
  return s;
}

static bool nvs_put(const char *key, const std::string &value) {
  nvs_handle_t h;
  if (nvs_open(NVS_SPACE, NVS_READWRITE, &h) != ESP_OK)
    return false;
  esp_err_t err = value.empty() ? nvs_erase_key(h, key) : nvs_set_str(h, key, value.c_str());
  if (err == ESP_ERR_NVS_NOT_FOUND)
    err = ESP_OK;
  if (err == ESP_OK)
    err = nvs_commit(h);
  nvs_close(h);
  return err == ESP_OK;
}

void MnemoRelay::setup() {
  this->url_ = nvs_text("rurl");
  this->token_ = nvs_text("rtoken");
  std::string key;
  this->have_key_ = decode_base64(nvs_text("rkey"), key) && key.size() == sizeof this->key_;
  if (this->have_key_)
    memcpy(this->key_, key.data(), sizeof this->key_);
  this->pcm_ = static_cast<int16_t *>(heap_caps_malloc(MAX_SAMPLES * 2, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
  if (this->pcm_ == nullptr) {
    ESP_LOGE(TAG, "Not enough PSRAM");
    this->mark_failed();
    return;
  }
  this->source_->add_data_callback([this](const microphone::AudioCapture &capture) {
    this->capture_(capture.data.data(), capture.data.size());
  });
  web_server_base::global_web_server_base->add_handler_without_auth(new SetupPage(this));
}

void MnemoRelay::dump_config() {
  ESP_LOGCONFIG(TAG, "Mnemo relay: %s", this->configured() ? "set up" : "not set up");
}

// --- listening -----------------------------------------------------------------

// Runs in the microphone task, always: the noise floor has to be known before somebody speaks.
void MnemoRelay::capture_(const uint8_t *data, size_t length) {
  const auto *in = reinterpret_cast<const int16_t *>(data);
  const bool keep = this->listening_;
  uint32_t at = this->samples_;
  for (size_t i = 0; i < length / 2; i++) {
    this->frame_sum_ += (int32_t) in[i] * in[i];
    if (keep && at < MAX_SAMPLES)
      this->pcm_[at++] = in[i];
    if (++this->frame_n_ < FRAME)
      continue;
    const float rms = sqrtf((float) this->frame_sum_ / FRAME);
    this->frame_sum_ = 0;
    this->frame_n_ = 0;
    if (keep && rms > std::max(3.0f * this->floor_, 150.0f)) {
      this->speech_frames_++;
      this->last_speech_ = at;
    }
    // Falls quickly, rises slowly (doubles in about 7 s), so speech does not lift it.
    this->floor_ = rms < this->floor_ ? this->floor_ * 0.7f + rms * 0.3f : this->floor_ * 1.002f;
    this->floor_ = std::min(1000.0f, std::max(10.0f, this->floor_));
  }
  if (keep)
    this->samples_ = at;
}

bool MnemoRelay::start() {
  if (this->state_ == WORKING || !this->configured() || this->pcm_ == nullptr)
    return false;
  this->stop();
  this->samples_ = this->speech_frames_ = this->last_speech_ = 0;
  this->state_ = LISTENING;
  this->since_ = millis();
  this->listening_ = true;
  return true;
}

void MnemoRelay::stop() {
  this->listening_ = false;
  if (this->state_ == WORKING) {
    this->cancelled_ = true;  // the task ends by itself, its answer is dropped
    return;
  }
  if (this->state_ == PLAYING || this->state_ == DRAINING)
    this->speaker_->stop();
  if (this->state_ != IDLE)
    this->end_("");
}

void MnemoRelay::end_(const std::string &error) {
  this->listening_ = false;
  this->state_ = IDLE;
  this->sound_.clear();
  if (!error.empty()) {
    ESP_LOGW(TAG, "%s", error.c_str());
    this->on_error_.trigger(error);
  }
  this->on_end_.trigger();
}

void MnemoRelay::finish_listening_() {
  const uint32_t at = this->samples_, last = this->last_speech_, frames = this->speech_frames_;
  if (millis() - this->since_ > 20000 && at < NOTHING_SAMPLES) {
    this->end_("microphone is silent");
    return;
  }
  const bool spoke = frames >= MIN_SPEECH_FRAMES;
  if (!spoke && at >= NOTHING_SAMPLES) {
    this->on_text_.trigger("");
    this->end_("");
    return;
  }
  if (!(spoke && at - last >= PAUSE_SAMPLES) && at < MAX_SAMPLES)
    return;
  this->listening_ = false;
  this->state_ = WORKING;
  this->work_ready_ = this->cancelled_ = false;
  ESP_LOGD(TAG, "Question: %.1f s, noise floor %.0f", at / (float) RATE, this->floor_);
  this->on_thinking_.trigger();
  if (xTaskCreate(MnemoRelay::work_task, "mnemo_relay", 8192, this, 1, nullptr) != pdPASS)
    this->end_("no memory for the upload");
}

// --- upload and answer, in its own task ---------------------------------------------

void MnemoRelay::work_task(void *param) {
  auto *self = static_cast<MnemoRelay *>(param);
  self->work_error_ = self->work_();
  if (self->client_ != nullptr)
    esp_http_client_cleanup(self->client_);
  self->client_ = nullptr;
  self->http_.clear();
  self->work_ready_ = true;
  vTaskDelete(nullptr);
}

std::string MnemoRelay::work_() {
  this->question_.clear();
  this->reply_text_.clear();
  this->sound_.clear();
  std::string id;
  {
    Blob wav, body;
    if (!this->encode_(wav) || !this->seal_(wav, body))
      return "could not encrypt the question";
    std::string error = this->post_(body, id);
    if (!error.empty())
      return error;
  }
  Blob plain;
  std::string error = this->fetch_(id, plain);
  if (!error.empty())
    return error;
  Reply reply(&this->sound_);
  for (size_t i = 0; i < plain.size; i++)
    reply.feed(plain.data[i]);
  if (!reply.finished() || !reply.ok)
    return "answer not readable";
  this->question_ = reply.question;
  this->reply_text_ = reply.answer;
  if (reply.answer.empty() && !reply.error.empty())
    return "server: " + reply.error;
  return "";
}

// Two marks at the end of every recording. ROOM: this device answers aloud to everybody in the
// room, so the server treats it as a device of its own, without private knowledge unless the owner
// allows it. MARK, always last: the answer may be compressed.
static const uint8_t ROOM[16] = {'m', 'n', 'm', 'o', 8, 0, 0, 0, 'o', 'r', 't', '=', 'r', 'a', 'u', 'm'};
static const uint8_t MARK[16] = {'m', 'n', 'm', 'o', 8, 0, 0, 0, 't', 'o', 'n', '=', 'i', 'm', 'a', 0};

// The recording as IMA ADPCM, a quarter of the size, in the terminal's format.
bool MnemoRelay::encode_(Blob &wav) {
  const uint32_t samples = this->samples_;
  const uint32_t blocks = (samples + IMA_SAMPLES - 1) / IMA_SAMPLES, bytes = blocks * IMA_BLOCK;
  uint8_t h[60];
  auto put32 = [&h](int at, uint32_t v) { memcpy(h + at, &v, 4); };
  auto put16 = [&h](int at, uint16_t v) { memcpy(h + at, &v, 2); };
  memcpy(h, "RIFF", 4);
  put32(4, sizeof h - 8 + bytes + sizeof ROOM + sizeof MARK);
  memcpy(h + 8, "WAVEfmt ", 8);
  put32(16, 20);
  put16(20, 0x11);
  put16(22, 1);
  put32(24, RATE);
  put32(28, RATE * IMA_BLOCK / IMA_SAMPLES);
  put16(32, IMA_BLOCK);
  put16(34, 4);
  put16(36, 2);
  put16(38, IMA_SAMPLES);
  memcpy(h + 40, "fact", 4);
  put32(44, 4);
  put32(48, samples);
  memcpy(h + 52, "data", 4);
  put32(56, bytes);
  if (!wav.reserve(sizeof h + bytes + sizeof ROOM + sizeof MARK))
    return false;
  bool ok = wav.append(h, sizeof h);
  auto ima = std::make_unique<ImaWriter>();
  ima->reset();
  for (uint32_t i = 0; i < samples; i++)
    if (ima->add(this->pcm_[i]))
      ok = ok && wav.append(ima->block, IMA_BLOCK);
  if (ima->pad())
    ok = ok && wav.append(ima->block, IMA_BLOCK);
  return ok && wav.append(ROOM, sizeof ROOM) && wav.append(MARK, sizeof MARK);
}

static psa_status_t import_key(const uint8_t *key, psa_key_usage_t usage, psa_key_id_t *id) {
  psa_key_attributes_t a = PSA_KEY_ATTRIBUTES_INIT;
  psa_set_key_type(&a, PSA_KEY_TYPE_AES);
  psa_set_key_bits(&a, 256);
  psa_set_key_usage_flags(&a, usage);
  psa_set_key_algorithm(&a, PSA_ALG_GCM);
  return psa_import_key(&a, key, 32, id);
}

// {"c": base64(nonce || ciphertext || tag)}. The server carries out each nonce only once, so the
// finished body is sent again as it is if the connection breaks.
bool MnemoRelay::seal_(const Blob &plain, Blob &body) {
  Blob sealed;
  if (!sealed.reserve(12 + plain.size + 16))
    return false;
  esp_fill_random(sealed.data, 12);
  psa_key_id_t key;
  if (import_key(this->key_, PSA_KEY_USAGE_ENCRYPT, &key) != PSA_SUCCESS)
    return false;
  size_t n = 0;
  psa_status_t status = psa_aead_encrypt(key, PSA_ALG_GCM, sealed.data, 12, nullptr, 0, plain.data, plain.size,
                                         sealed.data + 12, plain.size + 16, &n);
  psa_destroy_key(key);
  if (status != PSA_SUCCESS || n != plain.size + 16)
    return false;
  sealed.size = 12 + n;
  return body.reserve(sealed.size / 3 * 4 + 16) && body.append("{\"c\":\"", 6) &&
         append_base64(body, sealed.data, sealed.size) && body.append("\"}", 2);
}

bool MnemoRelay::unseal_(Blob &sealed, Blob &plain) {
  if (sealed.size < 28 || !plain.reserve(sealed.size - 12))
    return false;
  psa_key_id_t key;
  if (import_key(this->key_, PSA_KEY_USAGE_DECRYPT, &key) != PSA_SUCCESS)
    return false;
  psa_status_t status = psa_aead_decrypt(key, PSA_ALG_GCM, sealed.data, 12, nullptr, 0, sealed.data + 12,
                                         sealed.size - 12, plain.data, plain.capacity, &plain.size);
  psa_destroy_key(key);
  return status == PSA_SUCCESS;
}

esp_err_t MnemoRelay::on_http(esp_http_client_event_t *event) {
  auto *self = static_cast<MnemoRelay *>(event->user_data);
  if (event->event_id == HTTP_EVENT_ON_DATA &&
      (self->http_.size + event->data_len > MAX_REPLY || !self->http_.append(event->data, event->data_len)))
    return ESP_FAIL;
  return ESP_OK;
}

// HTTP status, or a negative number if nothing complete came back. The connection stays open for
// the next call, a new TLS connection costs about a second.
int MnemoRelay::request_(const std::string &path, const Blob *body) {
  const std::string url = this->url_ + path;
  if (this->client_ == nullptr) {
    esp_http_client_config_t config = {};
    config.url = url.c_str();
    config.cert_pem = RELAY_ROOT_CA;
    config.timeout_ms = 12000;
    config.buffer_size = 2048;
    config.buffer_size_tx = 2048;
    config.keep_alive_enable = true;
    config.disable_auto_redirect = true;
    config.event_handler = MnemoRelay::on_http;
    config.user_data = this;
    this->client_ = esp_http_client_init(&config);
    if (this->client_ == nullptr)
      return -1;
    esp_http_client_set_header(this->client_, "Authorization", ("Bearer " + this->token_).c_str());
  }
  esp_http_client_set_url(this->client_, url.c_str());
  esp_http_client_set_method(this->client_, body != nullptr ? HTTP_METHOD_POST : HTTP_METHOD_GET);
  if (body != nullptr) {
    esp_http_client_set_header(this->client_, "Content-Type", "application/json");
    esp_http_client_set_post_field(this->client_, reinterpret_cast<const char *>(body->data), body->size);
  } else {
    esp_http_client_delete_header(this->client_, "Content-Type");
    esp_http_client_set_post_field(this->client_, nullptr, 0);
  }
  this->http_.size = 0;
  esp_err_t err = esp_http_client_perform(this->client_);
  if (err == ESP_OK)
    return esp_http_client_get_status_code(this->client_);
  ESP_LOGD(TAG, "Request failed: %s", esp_err_to_name(err));
  esp_http_client_cleanup(this->client_);
  this->client_ = nullptr;
  return -1;
}

std::string MnemoRelay::post_(const Blob &body, std::string &id) {
  int code = -1;
  for (int attempt = 0; attempt < 3 && code < 0; attempt++)
    code = this->request_("/sprache", &body);
  if (code < 0)
    return "relay not reachable";
  if (code != 200 && code != 201)
    return "relay HTTP " + std::to_string(code);
  Envelope e(nullptr);
  for (size_t i = 0; i < this->http_.size; i++)
    e.feed(this->http_.data[i]);
  if (e.id.empty() || e.id.find_first_not_of("0123456789abcdef") != std::string::npos)
    return "relay gave no job number";
  id = e.id;
  return "";
}

std::string MnemoRelay::fetch_(const std::string &id, Blob &plain) {
  const uint32_t start = millis();
  int fails = 0;
  std::string error = "relay: no answer";
  vTaskDelay(pdMS_TO_TICKS(1500));
  while (millis() - start < REPLY_TIMEOUT_MS && !this->cancelled_) {
    int code = this->request_("/antwort/" + id, nullptr);
    if (code == 200) {
      Blob sealed;
      Envelope e(&sealed);
      for (size_t i = 0; i < this->http_.size; i++)
        e.feed(this->http_.data[i]);
      if (e.finished() && e.status == "offen") {
        fails = 0;
        vTaskDelay(pdMS_TO_TICKS(600));
        continue;
      }
      this->http_.clear();
      if (e.finished() && e.ok && e.b64.complete() && this->unseal_(sealed, plain))
        return "";
      error = "answer damaged";
    } else {
      error = code < 0 ? "relay not reachable" : "relay HTTP " + std::to_string(code);
      if (code >= 400 && code < 500 && code != 429)
        return error;
    }
    if (++fails >= 8)
      return error;
    vTaskDelay(pdMS_TO_TICKS(400 * fails));
  }
  return error;
}

// --- answer --------------------------------------------------------------------

void MnemoRelay::work_done_() {
  this->work_ready_ = false;
  if (this->cancelled_) {
    this->end_("");
    return;
  }
  if (!this->work_error_.empty()) {
    this->end_(this->work_error_);
    return;
  }
  this->on_text_.trigger(this->question_);
  this->find_sound_();
  if (this->sound_end_ <= this->sound_pos_) {
    this->end_(this->question_.empty() ? "" : "answer without sound");  // nothing understood is no error
    return;
  }
  this->out_pos_ = this->out_bytes_ = 0;
  this->state_ = PLAYING;
  this->on_reply_.trigger();
  this->speaker_->set_audio_stream_info(audio::AudioStreamInfo(16, 1, RATE));
  this->speaker_->start();
}

// Finds the samples in the WAV; sound_block_ is the ADPCM block size, 0 = 16 bit PCM.
void MnemoRelay::find_sound_() {
  const uint8_t *d = this->sound_.data;
  const size_t size = this->sound_.size;
  this->sound_pos_ = this->sound_end_ = this->sound_block_ = 0;
  if (size < 44 || memcmp(d, "RIFF", 4) != 0)
    return;
  for (size_t pos = 12; pos + 8 <= size;) {
    uint32_t len;
    memcpy(&len, d + pos + 4, 4);
    if (!memcmp(d + pos, "data", 4)) {
      this->sound_pos_ = pos + 8;
      this->sound_end_ = std::min<size_t>(size, this->sound_pos_ + (size_t) len);  // streamed: length unknown
      return;
    }
    if (len > size)
      return;
    if (!memcmp(d + pos, "fmt ", 4) && pos + 24 <= size && d[pos + 8] == 0x11) {
      this->sound_block_ = d[pos + 20] | d[pos + 21] << 8;
      if (this->sound_block_ < 8 || this->sound_block_ > IMA_BLOCK)
        return;
    }
    pos += 8 + len + (len & 1);
  }
}

void MnemoRelay::play_() {
  while (true) {
    if (this->out_pos_ == this->out_bytes_) {
      const size_t left = this->sound_end_ - this->sound_pos_;
      const size_t want = this->sound_block_ ? this->sound_block_ : sizeof this->out_;
      const size_t take = std::min(left, want);
      size_t samples = 0;
      if (this->sound_block_) {
        samples = ima_decode_block(this->sound_.data + this->sound_pos_, take, this->out_, 2048);
      } else {
        samples = take / 2;
        memcpy(this->out_, this->sound_.data + this->sound_pos_, samples * 2);
      }
      this->sound_pos_ += take;
      if (samples == 0) {
        this->speaker_->finish();
        this->state_ = DRAINING;
        this->since_ = millis();
        return;
      }
      this->out_pos_ = 0;
      this->out_bytes_ = samples * 2;
    }
    size_t n = this->speaker_->play(reinterpret_cast<uint8_t *>(this->out_) + this->out_pos_,
                                    this->out_bytes_ - this->out_pos_);
    if (n == 0)
      return;  // full, go on in the next loop
    this->since_ = millis();
    this->out_pos_ += n;
  }
}

void MnemoRelay::loop() {
  this->console_();
  this->add_networks_();
  switch (this->state_) {
    case IDLE:
      break;
    case LISTENING:
      this->finish_listening_();
      break;
    case WORKING:
      if (this->work_ready_)
        this->work_done_();
      break;
    case PLAYING:
      this->play_();
      if (this->state_ == PLAYING && millis() - this->since_ > 5000) {
        this->speaker_->stop();
        this->end_("speaker does not take the answer");
      }
      break;
    case DRAINING:
      if (this->speaker_->is_stopped() || millis() - this->since_ > 3000)
        this->end_("");
      break;
  }
}

// --- Wi-Fi and USB setup --------------------------------------------------------

// The network at home stays in ESPHome's own storage, the others are added after it. ESPHome then
// joins whichever is there.
void MnemoRelay::add_networks_() {
  if (this->networks_added_)
    return;
  this->networks_added_ = true;
  if (!wifi::global_wifi_component->has_sta())
    return;
  for (int i = 0; i < MNEMO_RELAY_MAX_NETWORKS; i++) {
    std::string n = std::to_string(i), ssid = nvs_text(("ws" + n).c_str()), pass = nvs_text(("wp" + n).c_str());
    if (ssid.empty())
      continue;
    wifi::WiFiAP ap;
    ap.set_ssid(ssid.c_str());
    ap.set_password(pass.c_str());
    wifi::global_wifi_component->add_sta(ap);
  }
}

// improv_serial has no way to share the console, so this loop reads it and hands every byte on.
// Its members are protected and the class is final; naming a member in an explicit template
// instantiation is the one place where C++ allows that.
using Improv = improv_serial::ImprovSerialComponent;
template<typename Tag, typename Tag::Type Member> struct Open {
  friend typename Tag::Type member(Tag) { return Member; }
};
struct ParseByte {
  using Type = bool (Improv::*)(uint8_t);
  friend Type member(ParseByte);
};
struct ResetFrame {
  using Type = void (Improv::*)();
  friend Type member(ResetFrame);
};
struct LastByte {
  using Type = uint32_t Improv::*;
  friend Type member(LastByte);
};
template struct Open<ParseByte, &Improv::parse_improv_serial_byte_>;
template struct Open<ResetFrame, &Improv::reset_rx_buffer_>;
template struct Open<LastByte, &Improv::last_read_byte_>;

static void improv_feed(uint8_t byte) {
  Improv *improv = improv_serial::global_improv_serial_component;
  if ((improv->*member(ParseByte()))(byte)) {
    improv->*member(LastByte()) = App.get_loop_component_start_time();
  } else {
    (improv->*member(ResetFrame()))();
  }
}

void MnemoRelay::console_() {
  uint8_t byte;
  while (logger::global_logger->console_read(byte)) {
    improv_feed(byte);
    if (byte != '\n' && byte != '\r') {
      if (this->line_.size() < 500)
        this->line_ += (char) byte;
      continue;
    }
    size_t at = this->line_.rfind("mnemo-");  // bytes of another protocol may stand before it
    if (at != std::string::npos) {
      std::string answer = "\nmnemo: " + this->command_(this->line_.substr(at)) + "\n";
      logger::global_logger->console_write(reinterpret_cast<const uint8_t *>(answer.data()), answer.size());
    }
    std::fill(this->line_.begin(), this->line_.end(), 0);  // may hold a password
    this->line_.clear();
  }
}

// mnemo-info | mnemo-netz <ssid> <password> | mnemo-netze-leeren | mnemo-relais <url> <token> <key>
// All values in base64. Nothing stored can be read back.
std::string MnemoRelay::command_(const std::string &line) {
  std::vector<std::string> word;
  for (size_t at = 0; at <= line.size();) {
    size_t end = std::min(line.find(' ', at), line.size());
    word.push_back(line.substr(at, end - at));
    at = end + 1;
  }
  std::vector<std::string> v;
  for (size_t i = 1; i < word.size(); i++) {
    std::string s;
    if (!decode_base64(word[i], s))
      return "fehler Wert unlesbar";
    v.push_back(s);
  }
  if (word[0] == "mnemo-info")
    return "ok netze=" + std::to_string(this->extra_networks()) + " relais=" + (this->configured() ? "1" : "0") +
           " wlan=" + (network::is_connected() ? "1" : "0");
  std::string error = "unbekannt";
  if (word[0] == "mnemo-netz" && v.size() == 2)
    error = this->save_network(v[0], v[1], false);
  else if (word[0] == "mnemo-netze-leeren")
    error = this->forget_networks();
  else if (word[0] == "mnemo-relais" && v.size() == 3)
    error = this->save_access(v[0], v[1], v[2]);
  return error.empty() ? "ok" : "fehler " + error;
}

int MnemoRelay::extra_networks() const {
  int n = 0;
  for (int i = 0; i < MNEMO_RELAY_MAX_NETWORKS; i++)
    n += !nvs_text(("ws" + std::to_string(i)).c_str()).empty();
  return n;
}

// The setup page calls these from the web server's task, so everything but NVS waits for the main loop.
void MnemoRelay::restart_soon_() {
  this->defer([this]() { this->set_timeout("restart", 1500, []() { App.safe_reboot(); }); });
}

std::string MnemoRelay::save_network(const std::string &ssid, const std::string &password, bool home) {
  if (ssid.empty() || ssid.size() > 32)
    return "Name fehlt oder ist zu lang";
  if (!password.empty() && (password.size() < 8 || password.size() > 64))
    return "Das Passwort hat 8 bis 64 Zeichen";
  if (home || !wifi::global_wifi_component->has_sta()) {
    this->defer([this, ssid, password]() {
      wifi::global_wifi_component->save_wifi_sta(ssid, password);
      this->restart_soon_();
    });
    return "";
  }
  int slot = -1;
  for (int i = MNEMO_RELAY_MAX_NETWORKS - 1; i >= 0; i--)
    if (nvs_text(("ws" + std::to_string(i)).c_str()).empty())
      slot = i;
  for (int i = 0; i < MNEMO_RELAY_MAX_NETWORKS; i++)
    if (nvs_text(("ws" + std::to_string(i)).c_str()) == ssid)
      slot = i;
  if (slot < 0)
    return "Alle Plätze sind belegt";
  std::string n = std::to_string(slot);
  if (!nvs_put(("wp" + n).c_str(), password) || !nvs_put(("ws" + n).c_str(), ssid))
    return "Speicherfehler";
  this->restart_soon_();
  return "";
}

std::string MnemoRelay::forget_networks() {
  for (int i = 0; i < MNEMO_RELAY_MAX_NETWORKS; i++) {
    nvs_put(("ws" + std::to_string(i)).c_str(), "");
    nvs_put(("wp" + std::to_string(i)).c_str(), "");
  }
  this->restart_soon_();
  return "";
}

std::string MnemoRelay::save_code(const std::string &code) {
  std::string all;
  const bool ok = decode_base64(code, all);
  const size_t a = all.find('|'), b = a == std::string::npos ? a : all.find('|', a + 1);
  if (!ok || b == std::string::npos)
    return "Der Einrichtungscode ist unvollständig";
  return this->save_access(all.substr(0, a), all.substr(a + 1, b - a - 1), all.substr(b + 1));
}

std::string MnemoRelay::save_access(std::string url, const std::string &token, const std::string &key) {
  std::string raw;
  if (url.rfind("https://", 0) != 0)
    return "Die Adresse muss mit https:// beginnen";
  if (token.empty() || token.find_first_of(" \r\n") != std::string::npos)
    return "Token fehlt oder enthält Leerzeichen";
  if (!decode_base64(key, raw) || raw.size() != sizeof this->key_)
    return "Der Schlüssel ist nicht 32 Byte lang";
  while (url.back() == '/')
    url.pop_back();
  if (!nvs_put("rurl", url) || !nvs_put("rtoken", token) || !nvs_put("rkey", key))
    return "Speicherfehler";
  this->restart_soon_();   // read again at the start
  return "";
}

}  // namespace esphome::mnemo_relay
