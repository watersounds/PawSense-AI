#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace pawsense {

struct RuntimeConfig {
  std::string device_id = "esp32c3_01";
  std::string wifi_ssid;
  std::string wifi_password;
  std::string cam_url = "http://192.168.1.100:8088/api/v1/telemetry";
  std::string api_token;
  std::string ntp_server_1 = "ntp.aliyun.com";
  std::string ntp_server_2 = "pool.ntp.org";

  bool has_wifi_credentials() const { return !wifi_ssid.empty(); }

  // Returns a human-readable summary with password and api_token redacted.
  std::string format_masked_summary(bool loaded_from_nvs) const;
};

enum class CliAction : uint8_t {
  NONE = 0,
  HELP,
  SHOW,
  STATUS,
  UPDATED,
  SAVE,
  CLEAR,
  REBOOT,
  ERROR,
};

struct CliResult {
  CliAction action = CliAction::NONE;
  std::string message;
};

// Redacts secret arguments for `set pass ...` and `set token ...` before echoing to serial.
std::string mask_cli_echo(const std::string& raw_line);

// Parses and executes one CLI command against cfg. Does NOT persist to NVS directly;
// caller handles SAVE / CLEAR / SHOW / STATUS / REBOOT actions.
CliResult apply_cli_command(RuntimeConfig& cfg, const std::string& raw_line);

// Non-blocking line accumulator for USB Serial CLI input.
class SerialLineBuffer {
 public:
  static constexpr size_t kMaxLength = 256;

  enum class FeedStatus : uint8_t {
    COLLECTING = 0,
    LINE_READY,
    OVERFLOW_ERROR,
  };

  FeedStatus feed(char c, std::string& line_out);
  void reset();

 private:
  std::string buf_;
  bool prev_was_cr_ = false;
  bool overflow_ = false;
};

}  // namespace pawsense
