#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <optional>

namespace loza {

// Largest series the node ever filters; keeps the copy below on the stack.
constexpr std::size_t kMaxMedianCount = 16;

// Median of the first `count` values; empty when there are none.
//
// The median, unlike the mean, ignores a single spike caused by electrical
// noise on the long sensor cables. An even count gives the mean of the two
// middle values. Values beyond kMaxMedianCount are ignored.
template <typename T>
std::optional<float> medianOf(const T* values, std::size_t count) {
  count = std::min(count, kMaxMedianCount);
  if (count == 0) {
    return std::nullopt;
  }
  std::array<T, kMaxMedianCount> sorted{};
  std::copy(values, values + count, sorted.begin());
  std::sort(sorted.begin(), sorted.begin() + count);
  const std::size_t middle = count / 2;
  if (count % 2 == 1) {
    return static_cast<float>(sorted[middle]);
  }
  return (static_cast<float>(sorted[middle - 1]) + static_cast<float>(sorted[middle])) / 2.0F;
}

}  // namespace loza
