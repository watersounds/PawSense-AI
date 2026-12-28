#include "config_store.h"

#include <Preferences.h>

namespace {
constexpr const char* kKeySsid = "ssid";
constexpr const char* kKeyPass = "pass";
constexpr const char* kKeyUrl = "url";
constexpr const char* kKeyToken = "token";
constexpr const char* kKeyDeviceId = "device_id";
constexpr const char* kKeyNtp1 = "ntp1";
constexpr const char* kKeyNtp2 = "ntp2";

void load_if_present(Preferences& prefs, const char* key, std::string& target) {
  if (prefs.isKey(key)) {
    const String val = prefs.getString(key, "");
    target = val.c_str();
  }
}
}  // namespace

bool ConfigStore::load(pawsense::RuntimeConfig& cfg) const {
  Preferences prefs;
  // On a fresh chip where the namespace does not exist yet, begin(..., true) returns false.
  if (!prefs.begin(kNamespace, true)) {
    return false;
  }
  const bool has_any =
      prefs.isKey(kKeySsid) || prefs.isKey(kKeyPass) || prefs.isKey(kKeyUrl) ||
      prefs.isKey(kKeyToken) || prefs.isKey(kKeyDeviceId) || prefs.isKey(kKeyNtp1) ||
      prefs.isKey(kKeyNtp2);
  load_if_present(prefs, kKeySsid, cfg.wifi_ssid);
  load_if_present(prefs, kKeyPass, cfg.wifi_password);
  load_if_present(prefs, kKeyUrl, cfg.cam_url);
  load_if_present(prefs, kKeyToken, cfg.api_token);
  load_if_present(prefs, kKeyDeviceId, cfg.device_id);
  load_if_present(prefs, kKeyNtp1, cfg.ntp_server_1);
  load_if_present(prefs, kKeyNtp2, cfg.ntp_server_2);
  prefs.end();
  return has_any;
}

bool ConfigStore::save(const pawsense::RuntimeConfig& cfg) const {
  Preferences prefs;
  if (!prefs.begin(kNamespace, false)) {
    return false;
  }
  bool ok = true;
  ok = (prefs.putString(kKeySsid, cfg.wifi_ssid.c_str()) == cfg.wifi_ssid.size()) && ok;
  ok = (prefs.putString(kKeyPass, cfg.wifi_password.c_str()) == cfg.wifi_password.size()) && ok;
  ok = (prefs.putString(kKeyUrl, cfg.cam_url.c_str()) == cfg.cam_url.size()) && ok;
  ok = (prefs.putString(kKeyToken, cfg.api_token.c_str()) == cfg.api_token.size()) && ok;
  ok = (prefs.putString(kKeyDeviceId, cfg.device_id.c_str()) == cfg.device_id.size()) && ok;
  ok = (prefs.putString(kKeyNtp1, cfg.ntp_server_1.c_str()) == cfg.ntp_server_1.size()) && ok;
  ok = (prefs.putString(kKeyNtp2, cfg.ntp_server_2.c_str()) == cfg.ntp_server_2.size()) && ok;
  prefs.end();
  return ok;
}

bool ConfigStore::clear() const {
  Preferences prefs;
  if (!prefs.begin(kNamespace, false)) {
    return false;
  }
  const bool ok = prefs.clear();
  prefs.end();
  return ok;
}
