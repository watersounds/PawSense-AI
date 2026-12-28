#include "wifi_manager.h"

#include <Arduino.h>
#include <WiFi.h>

#include "config.h"

WifiManager::WifiManager(uint32_t reconnect_interval_ms)
    : reconnect_interval_ms_(reconnect_interval_ms) {}

void WifiManager::begin(const char* ssid, const char* password) {
  ssid_ = ssid;
  password_ = password;
  started_ = true;
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.setTxPower(PAWSENSE_WIFI_TX_POWER);
  WiFi.begin(ssid_, password_);
  last_attempt_ms_ = millis();
  Serial.println("[wifi] connecting...");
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
    WiFi.begin(ssid_, password_);
  }
}

bool WifiManager::is_connected() const {
  return WiFi.status() == WL_CONNECTED;
}

int32_t WifiManager::rssi_dbm() const {
  return is_connected() ? static_cast<int32_t>(WiFi.RSSI()) : 0;
}
