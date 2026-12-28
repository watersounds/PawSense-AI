#pragma once

#include "pawsense_core/runtime_config.h"

// Persistent NVS storage wrapper using ESP32 Preferences.
class ConfigStore {
 public:
  static constexpr const char* kNamespace = "pawsense";

  // Loads saved keys into cfg. Returns false if namespace does not exist yet
  // (fresh chip) or cannot be opened; cfg retains its prior default values.
  bool load(pawsense::RuntimeConfig& cfg) const;

  // Saves all runtime configuration keys to NVS.
  bool save(const pawsense::RuntimeConfig& cfg) const;

  // Erases all keys inside the pawsense NVS namespace.
  bool clear() const;
};
