#include "wifi_manager.h"

#include <Arduino.h>
#include <WiFi.h>

#include "config.h"

WifiManager::WifiManager(uint32_t reconnect_interval_ms)
    : reconnect_interval_ms_(reconnect_interval_ms) {}

void WifiManager::begin(const std::string& ssid, const std::string& password) {
  ssid_ = ssid;
  password_ = password;
  was_connected_ = false;
  last_attempt_ms_ = millis();

  if (ssid_.empty()) {
    started_ = false;
    WiFi.disconnect(true, false);
    WiFi.mode(WIFI_OFF);
    Serial.println("[wifi] not configured (run 'set ssid ...', 'set pass ...', 'save')");
    return;
  }

  started_ = true;
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.setTxPower(PAWSENSE_WIFI_TX_POWER);
  WiFi.disconnect(false, false);
  const char* pass_ptr = password_.empty() ? nullptr : password_.c_str();
  WiFi.begin(ssid_.c_str(), pass_ptr);
  Serial.printf("[wifi] connecting to '%s'...\n", ssid_.c_str());
}

void WifiManager::poll(uint32_t now_ms) {
  if (!started_) {
    return;
  }
  const bool connected = is_connected();
  if (connected && !was_connected_) {
    Serial.printf("[wifi] connected, RSSI=%ld dBm, ip=%s\n",
                  static_cast<long>(WiFi.RSSI()),
                  WiFi.localIP().toString().c_str());
    was_connected_ = true;
    return;
  }
  if (!connected && was_connected_) {
    Serial.println("[wifi] disconnected");
    was_connected_ = false;
  }
  if (!connected && static_cast<uint32_t>(now_ms - last_attempt_ms_) >= reconnect_interval_ms_) {
    last_attempt_ms_ = now_ms;
    reconnect_count_++;
    Serial.printf("[wifi] reconnect attempt #%lu\n", static_cast<unsigned long>(reconnect_count_));
    WiFi.disconnect(false, false);
    const char* pass_ptr = password_.empty() ? nullptr : password_.c_str();
    WiFi.begin(ssid_.c_str(), pass_ptr);
  }
}

bool WifiManager::is_connected() const {
  return started_ && WiFi.status() == WL_CONNECTED;
}

int32_t WifiManager::rssi_dbm() const {
  return is_connected() ? static_cast<int32_t>(WiFi.RSSI()) : 0;
}
