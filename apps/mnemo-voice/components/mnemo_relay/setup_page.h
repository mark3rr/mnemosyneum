#pragma once

#include "esphome/components/web_server_base/web_server_base.h"

namespace esphome::mnemo_relay {

class MnemoRelay;

/// The page on the device's own setup network. It answers before ESPHome's captive portal, which
/// would replace the network at home with every new one.
class SetupPage : public AsyncWebHandler {
 public:
  explicit SetupPage(MnemoRelay *relay) : relay_(relay) {}
  bool canHandle(AsyncWebServerRequest *request) const override;
  void handleRequest(AsyncWebServerRequest *request) override;

 protected:
  MnemoRelay *relay_;
};

}  // namespace esphome::mnemo_relay
