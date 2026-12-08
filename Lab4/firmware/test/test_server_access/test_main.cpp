#include <unity.h>

#include <cstdio>
#include <cstring>

#include "server_access.h"

using loza::ServerAccess;

namespace {

constexpr char kNodeId[] = "3f2c1a9e-8b7d-4e6f-9a01-23456789abcd";

ServerAccess access(const char* baseUrl) {
  ServerAccess result;
  std::snprintf(result.baseUrl, sizeof(result.baseUrl), "%s", baseUrl);
  std::snprintf(result.nodeId, sizeof(result.nodeId), "%s", kNodeId);
  std::snprintf(result.deviceKey, sizeof(result.deviceKey), "%s", "secret");
  return result;
}

}  // namespace

void setUp() {}
void tearDown() {}

void test_url_of_node_resource() {
  char url[loza::kUrlCapacity];
  TEST_ASSERT_TRUE(loza::buildNodeUrl(access("http://10.0.0.5:8000"), "config", url));
  TEST_ASSERT_EQUAL_STRING(
      "http://10.0.0.5:8000/api/v1/nodes/3f2c1a9e-8b7d-4e6f-9a01-23456789abcd/config", url);
}

void test_trailing_slashes_are_ignored() {
  char url[loza::kUrlCapacity];
  TEST_ASSERT_TRUE(loza::buildNodeUrl(access("https://vineyard.example//"), "config", url));
  TEST_ASSERT_EQUAL_STRING(
      "https://vineyard.example/api/v1/nodes/3f2c1a9e-8b7d-4e6f-9a01-23456789abcd/config", url);
}

void test_longest_base_url_always_fits() {
  char longBase[loza::kBaseUrlCapacity];
  std::memset(longBase, 'a', sizeof(longBase) - 1);
  longBase[sizeof(longBase) - 1] = '\0';
  char url[loza::kUrlCapacity];
  TEST_ASSERT_TRUE(loza::buildNodeUrl(access(longBase), "measurements:batch", url));
}

void test_url_that_does_not_fit_is_refused() {
  char longResource[loza::kUrlCapacity];
  std::memset(longResource, 'r', sizeof(longResource) - 1);
  longResource[sizeof(longResource) - 1] = '\0';
  char url[loza::kUrlCapacity];
  TEST_ASSERT_FALSE(loza::buildNodeUrl(access("http://host"), longResource, url));
}

void test_completeness() {
  TEST_ASSERT_TRUE(loza::isComplete(access("http://host")));
  ServerAccess noKey = access("http://host");
  noKey.deviceKey[0] = '\0';
  TEST_ASSERT_FALSE(loza::isComplete(noKey));
  TEST_ASSERT_FALSE(loza::isComplete(ServerAccess{}));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_url_of_node_resource);
  RUN_TEST(test_trailing_slashes_are_ignored);
  RUN_TEST(test_longest_base_url_always_fits);
  RUN_TEST(test_url_that_does_not_fit_is_refused);
  RUN_TEST(test_completeness);
  return UNITY_END();
}
