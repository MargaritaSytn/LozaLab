#include "config_sync.h"

#include "server_access.h"

namespace loza {

namespace {
constexpr char kConfigResource[] = "config";
}  // namespace

SyncReport ConfigSync::sync(NodeSettings& settings) {
  SyncReport report;
  char url[kUrlCapacity];
  if (!isComplete(settings.server) || !buildNodeUrl(settings.server, kConfigResource, url)) {
    report.status = SyncStatus::kNotConfigured;
    return report;
  }
  const HttpResponse response =
      transport_.get(url, settings.server.deviceKey, response_.data(), response_.size());
  report.httpStatus = response.status;
  if (response.status == kHttpUnauthorized) {
    report.status = SyncStatus::kUnauthorized;
    return report;
  }
  RemoteConfig config;
  if (response.status != kHttpOk || !parseRemoteConfig(response_.data(), response.length, config)) {
    report.status = SyncStatus::kFailed;
    return report;
  }
  report.serverTimeMs = config.serverTimeMs;
  report.apply = applyRemoteConfig(config, settings);
  report.status = report.apply.newVersion ? SyncStatus::kApplied : SyncStatus::kUnchanged;
  return report;
}

}  // namespace loza
