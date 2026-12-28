#include "pawsense_core/runtime_config.h"

#include <cctype>
#include <cstdio>

namespace pawsense {

namespace {

std::string trim_line(const std::string& s) {
  size_t start = 0;
  while (start < s.size() && (s[start] == ' ' || s[start] == '\t' || s[start] == '\r' || s[start] == '\n')) {
    start++;
  }
  size_t end = s.size();
  while (end > start && (s[end - 1] == ' ' || s[end - 1] == '\t' || s[end - 1] == '\r' || s[end - 1] == '\n')) {
    end--;
  }
  return s.substr(start, end - start);
}

std::string to_lower_ascii(const std::string& s) {
  std::string out = s;
  for (char& c : out) {
    c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  }
  return out;
}

bool has_control_char(const std::string& s) {
  for (unsigned char c : s) {
    if (c < 0x20U || c == 0x7FU) {
      return true;
    }
  }
  return false;
}

bool has_whitespace_or_control(const std::string& s) {
  for (unsigned char c : s) {
    if (c <= 0x20U || c == 0x7FU) {
      return true;
    }
  }
  return false;
}

std::string mask_secret(const std::string& s) {
  if (s.empty()) {
    return "<empty>";
  }
  char buf[32];
  std::snprintf(buf, sizeof(buf), "*** (len=%u)", static_cast<unsigned int>(s.size()));
  return std::string(buf);
}

bool is_secret_key(const std::string& key_lower) {
  return key_lower == "pass" || key_lower == "token";
}

bool starts_with_http_scheme(const std::string& url) {
  return url.rfind("http://", 0) == 0 || url.rfind("https://", 0) == 0;
}

std::string help_text() {
  return "Commands:\n"
         "  help | ?                     Show this help\n"
         "  show                         Show current config (secrets masked)\n"
         "  status                       Print live telemetry/sensor status\n"
         "  set ssid <wifi_ssid>         Set Wi-Fi SSID (1-32 bytes)\n"
         "  set pass <wifi_password>     Set Wi-Fi password (0-64 bytes)\n"
         "  set url <telemetry_url>      Set http(s)://.../api/v1/telemetry\n"
         "  set token <api_token>        Set optional X-PawSense-Token\n"
         "  set device_id <id>           Set device_id (1-64 chars, no spaces)\n"
         "  set ntp1 <host>              Set primary NTP server\n"
         "  set ntp2 <host>              Set secondary NTP server\n"
         "  unset <ssid|pass|token>      Clear field\n"
         "  save                         Save config to NVS and apply immediately\n"
         "  clear                        Erase NVS config and reload defaults\n"
         "  reboot                       Restart ESP32-C3";
}

}  // namespace

std::string RuntimeConfig::format_masked_summary(bool loaded_from_nvs) const {
  std::string out;
  out.reserve(320);
  out += "Config (source: ";
  out += loaded_from_nvs ? "NVS" : "defaults";
  out += "):\n";
  out += "  device_id : " + (device_id.empty() ? "<empty>" : device_id) + "\n";
  out += "  ssid      : " + (wifi_ssid.empty() ? "<empty>" : wifi_ssid) + "\n";
  out += "  pass      : " + mask_secret(wifi_password) + "\n";
  out += "  url       : " + (cam_url.empty() ? "<empty>" : cam_url) + "\n";
  out += "  token     : " + mask_secret(api_token) + "\n";
  out += "  ntp1      : " + (ntp_server_1.empty() ? "<empty>" : ntp_server_1) + "\n";
  out += "  ntp2      : " + (ntp_server_2.empty() ? "<empty>" : ntp_server_2);
  return out;
}

std::string mask_cli_echo(const std::string& raw_line) {
  const std::string line = trim_line(raw_line);
  const size_t sp1 = line.find_first_of(" \t");
  if (sp1 == std::string::npos) {
    return line;
  }
  const std::string verb = to_lower_ascii(line.substr(0, sp1));
  if (verb != "set") {
    return line;
  }
  const size_t key_start = line.find_first_not_of(" \t", sp1);
  if (key_start == std::string::npos) {
    return line;
  }
  const size_t sp2 = line.find_first_of(" \t", key_start);
  if (sp2 == std::string::npos) {
    return line;
  }
  const std::string key = line.substr(key_start, sp2 - key_start);
  const std::string key_lower = to_lower_ascii(key);
  if (!is_secret_key(key_lower)) {
    return line;
  }
  // Treat single delimiter space after key as separator to preserve intentional spaces in value.
  const std::string value = line.substr(sp2 + 1);
  return "set " + key_lower + " " + mask_secret(value);
}

CliResult apply_cli_command(RuntimeConfig& cfg, const std::string& raw_line) {
  const std::string line = trim_line(raw_line);
  if (line.empty()) {
    return {CliAction::NONE, ""};
  }
  if (has_control_char(line)) {
    return {CliAction::ERROR, "Control characters are not allowed in CLI commands."};
  }

  const size_t sp1 = line.find_first_of(" \t");
  const std::string verb = to_lower_ascii(sp1 == std::string::npos ? line : line.substr(0, sp1));

  if (verb == "help" || verb == "?") {
    return {CliAction::HELP, help_text()};
  }
  if (verb == "show") {
    return {CliAction::SHOW, ""};
  }
  if (verb == "status") {
    return {CliAction::STATUS, ""};
  }
  if (verb == "save") {
    return {CliAction::SAVE, ""};
  }
  if (verb == "clear") {
    return {CliAction::CLEAR, ""};
  }
  if (verb == "reboot") {
    return {CliAction::REBOOT, ""};
  }

  if (verb == "unset") {
    if (sp1 == std::string::npos) {
      return {CliAction::ERROR, "Usage: unset <ssid|pass|token>"};
    }
    const size_t key_start = line.find_first_not_of(" \t", sp1);
    if (key_start == std::string::npos) {
      return {CliAction::ERROR, "Usage: unset <ssid|pass|token>"};
    }
    const std::string key = to_lower_ascii(trim_line(line.substr(key_start)));
    if (key == "ssid") {
      cfg.wifi_ssid.clear();
      return {CliAction::UPDATED, "Cleared ssid (run 'save' to persist)."};
    }
    if (key == "pass") {
      cfg.wifi_password.clear();
      return {CliAction::UPDATED, "Cleared pass (run 'save' to persist)."};
    }
    if (key == "token") {
      cfg.api_token.clear();
      return {CliAction::UPDATED, "Cleared token (run 'save' to persist)."};
    }
    return {CliAction::ERROR, "Unknown key for unset. Allowed: ssid, pass, token."};
  }

  if (verb == "set") {
    if (sp1 == std::string::npos) {
      return {CliAction::ERROR, "Usage: set <ssid|pass|url|token|device_id|ntp1|ntp2> <value>"};
    }
    const size_t key_start = line.find_first_not_of(" \t", sp1);
    if (key_start == std::string::npos) {
      return {CliAction::ERROR, "Usage: set <ssid|pass|url|token|device_id|ntp1|ntp2> <value>"};
    }
    const size_t sp2 = line.find_first_of(" \t", key_start);
    const std::string key =
        to_lower_ascii(sp2 == std::string::npos ? line.substr(key_start) : line.substr(key_start, sp2 - key_start));
    const std::string value = (sp2 == std::string::npos) ? "" : line.substr(sp2 + 1);

    if (key == "ssid") {
      if (value.empty() || value.size() > 32) {
        return {CliAction::ERROR, "ssid must be 1-32 bytes (use 'unset ssid' to clear)."};
      }
      cfg.wifi_ssid = value;
      return {CliAction::UPDATED, "Updated ssid (run 'save' to persist & connect)."};
    }
    if (key == "pass") {
      if (value.size() > 64) {
        return {CliAction::ERROR, "pass must be 0-64 bytes."};
      }
      cfg.wifi_password = value;
      return {CliAction::UPDATED, "Updated pass: " + mask_secret(value) + " (run 'save' to persist)."};
    }
    if (key == "url") {
      if (value.size() < 10 || value.size() > 256 || has_whitespace_or_control(value) ||
          !starts_with_http_scheme(value)) {
        return {CliAction::ERROR, "url must start with http:// or https:// (10-256 chars, no spaces)."};
      }
      cfg.cam_url = value;
      return {CliAction::UPDATED, "Updated url (run 'save' to persist)."};
    }
    if (key == "token") {
      if (value.size() > 128) {
        return {CliAction::ERROR, "token must be 0-128 bytes."};
      }
      cfg.api_token = value;
      return {CliAction::UPDATED, "Updated token: " + mask_secret(value) + " (run 'save' to persist)."};
    }
    if (key == "device_id") {
      if (value.empty() || value.size() > 64 || has_whitespace_or_control(value)) {
        return {CliAction::ERROR, "device_id must be 1-64 chars with no spaces."};
      }
      cfg.device_id = value;
      return {CliAction::UPDATED, "Updated device_id (run 'save' to persist)."};
    }
    if (key == "ntp1") {
      if (value.empty() || value.size() > 128 || has_whitespace_or_control(value)) {
        return {CliAction::ERROR, "ntp1 must be 1-128 chars with no spaces."};
      }
      cfg.ntp_server_1 = value;
      return {CliAction::UPDATED, "Updated ntp1 (run 'save' to persist)."};
    }
    if (key == "ntp2") {
      if (value.empty() || value.size() > 128 || has_whitespace_or_control(value)) {
        return {CliAction::ERROR, "ntp2 must be 1-128 chars with no spaces."};
      }
      cfg.ntp_server_2 = value;
      return {CliAction::UPDATED, "Updated ntp2 (run 'save' to persist)."};
    }
    return {CliAction::ERROR, "Unknown key '" + key + "'. Run 'help' for valid keys."};
  }

  return {CliAction::ERROR, "Unknown command '" + verb + "'. Run 'help' for available commands."};
}

void SerialLineBuffer::reset() {
  buf_.clear();
  prev_was_cr_ = false;
  overflow_ = false;
}

SerialLineBuffer::FeedStatus SerialLineBuffer::feed(char c, std::string& line_out) {
  if (c == '\r' || c == '\n') {
    if (c == '\n' && prev_was_cr_) {
      prev_was_cr_ = false;
      return FeedStatus::COLLECTING;
    }
    prev_was_cr_ = (c == '\r');
    if (overflow_) {
      overflow_ = false;
      buf_.clear();
      line_out.clear();
      return FeedStatus::OVERFLOW_ERROR;
    }
    line_out = buf_;
    buf_.clear();
    return FeedStatus::LINE_READY;
  }

  prev_was_cr_ = false;
  if (overflow_) {
    return FeedStatus::COLLECTING;
  }

  if (c == '\b' || c == 0x7F) {
    if (!buf_.empty()) {
      buf_.pop_back();
    }
    return FeedStatus::COLLECTING;
  }

  if (buf_.size() >= kMaxLength) {
    overflow_ = true;
    buf_.clear();
    return FeedStatus::COLLECTING;
  }

  buf_.push_back(c);
  return FeedStatus::COLLECTING;
}

}  // namespace pawsense
