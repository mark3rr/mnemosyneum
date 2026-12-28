#include "setup_page.h"

#include "mnemo_relay.h"

#include "esphome/components/wifi/scan_list.h"
#include "esphome/components/wifi/wifi_component.h"
#include "esphome/core/application.h"

namespace esphome::mnemo_relay {

static std::string html(const std::string &text) {
  std::string out;
  for (char c : text) {
    switch (c) {
      case '&': out += "&amp;"; break;
      case '<': out += "&lt;"; break;
      case '>': out += "&gt;"; break;
      case '"': out += "&quot;"; break;
      default: out += c;
    }
  }
  return out;
}

static const char *const HEAD =
    "<!doctype html><html lang=de><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
    "<style>body{margin:0 auto;max-width:480px;padding:20px;background:#060912;color:#e6ecff;"
    "font:17px/1.45 -apple-system,sans-serif}h1{font-size:1.4em;color:#b59aff}label{display:block;margin:14px 0 4px}"
    "input,select,button{box-sizing:border-box;width:100%;padding:13px;border-radius:10px;border:1px solid #2a3858;"
    "background:#101a30;color:#e6ecff;font-size:17px}input[type=checkbox]{width:auto;margin-right:8px}"
    "button{margin-top:18px;background:#67e4ff;color:#04121a;border:0;font-weight:700}details{margin-top:28px}"
    "summary,a{color:#67e4ff}p{color:#9aa7c9}</style>";

bool SetupPage::canHandle(AsyncWebServerRequest *request) const {
  if (!wifi::global_wifi_component->is_ap_active() || wifi::global_wifi_component->is_connected())
    return false;
  return request->method() == HTTP_GET || request->method() == HTTP_POST;
}

void SetupPage::handleRequest(AsyncWebServerRequest *request) {
  char buffer[AsyncWebServerRequest::URL_BUF_SIZE];
  const std::string url = request->url_to(buffer).str();
  std::string page = HEAD, error;
  const std::string name = html(App.get_friendly_name().str());
  page += "<title>" + name + "</title><h1>" + name + " einrichten</h1>";

  if (request->method() == HTTP_POST) {
    if (url == "/wlan") {
      std::string name = request->arg("anderes");
      if (name.empty())
        name = request->arg("name");
      error = this->relay_->save_network(name, request->arg("passwort"), request->hasArg("zuhause"));
    } else if (url == "/loeschen") {
      error = this->relay_->forget_networks();
    } else if (url == "/relais") {
      const std::string code = request->arg("code");
      error = code.empty() ? this->relay_->save_access(request->arg("adresse"), request->arg("token"), request->arg("schluessel"))
                           : this->relay_->save_code(code);
    } else {
      error = "Unbekannt";
    }
    page += error.empty() ? "<p>Gespeichert. Das Gerät startet neu und sucht das WLAN. Findet es keines, erscheint "
                            "sein Einrichtungs-WLAN nach etwa einer Minute wieder.</p>"
                          : "<p>Nicht gespeichert: " + html(error) + "</p><p><a style=color:#67e4ff href=/>Zurück</a></p>";
    request->send(request->beginResponse(200, "text/html", page));
    return;
  }

  page += "<form method=post action=/wlan><label for=n>WLAN</label><select id=n name=name>";
  {
    wifi::ScanResultsLock lock(wifi::global_wifi_component);
    const auto &results = wifi::global_wifi_component->get_scan_result();
    for (const auto &scan : results) {
      bool with_auth = false;
      if (!wifi::should_show_scan_entry(results, scan, with_auth))
        continue;
      const auto &ssid = scan.get_ssid();
      page += "<option>" + html(std::string(ssid.c_str(), ssid.size())) + "</option>";
    }
  }
  page += "</select><label for=a>oder Name von Hand, zum Beispiel dein Hotspot</label>"
          "<input id=a name=anderes autocapitalize=off autocorrect=off maxlength=32>"
          "<label for=p>Passwort</label><input id=p name=passwort type=password maxlength=64>"
          "<label><input type=checkbox name=zuhause value=1>Das ist mein WLAN zu Hause (ersetzt das bisherige)</label>"
          "<button>Speichern</button></form>";
  page += "<p>Weitere WLANs gespeichert: " + std::to_string(this->relay_->extra_networks()) + " von " +
          std::to_string(MNEMO_RELAY_MAX_NETWORKS) + "</p>";
  page += "<details><summary>Relais-Zugang für unterwegs (";
  page += this->relay_->configured() ? "eingerichtet" : "fehlt";
  page += ")</summary><form method=post action=/relais><label>Einrichtungscode</label>"
          "<input name=code type=password autocapitalize=off><p>oder einzeln:</p><label>Adresse</label>"
          "<input name=adresse type=url placeholder='https://.../api/terminal'><label>Token</label>"
          "<input name=token type=password><label>Schlüssel</label><input name=schluessel type=password>"
          "<button>Speichern</button></form></details>"
          "<details><summary>Weitere WLANs löschen</summary><form method=post action=/loeschen>"
          "<button>Alle löschen, außer dem zu Hause</button></form></details>"
          "<p>basiert auf Mnemosyneum, github.com/Mark3rr/mnemosyneum</p>";
  request->send(request->beginResponse(200, "text/html", page));
}

}  // namespace esphome::mnemo_relay
