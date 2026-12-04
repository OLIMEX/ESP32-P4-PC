// An icon that stands in a text (components/smart_display/text_icons.h): which icon font goes behind which text font.
// Built as tools/check.sh builds every C++ test: clang++ -std=c++17 -Wall -Wextra -Werror -I. tests/test_text_icons.cpp
#include "components/smart_display/text_icons.h"
#include <cassert>
#include <cstdio>

struct Font { int32_t line_height = 0; const Font *fallback = nullptr; };

int main() {
  using text_icons::pick;
  // The standard look at scale 1: icons of 42, 26 and 18, text lines of 19 (16), 21 (18), 25 (21), 32 (27) and 45 (38).
  const Font big{42}, mini{26}, watch{18};
  assert(pick<Font>(19, {&big, &mini, &watch}) == &watch);
  assert(pick<Font>(21, {&big, &mini, &watch}) == &watch);
  assert(pick<Font>(25, {&big, &mini, &watch}) == &watch);  // 26 would stand a pixel out of its line
  assert(pick<Font>(32, {&big, &mini, &watch}) == &mini);
  assert(pick<Font>(45, {&big, &mini, &watch}) == &big);
  // The order of the list says nothing, and an icon font as tall as the line fits it.
  assert(pick<Font>(26, {&watch, &big, &mini}) == &mini);
  // Where every icon font is taller than the line, the smallest: an icon a little tall, never a box.
  assert(pick<Font>(12, {&big, &mini, &watch}) == &watch);
  // A font a board does not have is skipped, and none is no font.
  assert(pick<Font>(32, {nullptr, &watch}) == &watch);
  assert(pick<Font>(32, {nullptr}) == nullptr);
  assert(pick<Font>(32, {}) == nullptr);

  // bind hangs the choice behind each text font and says so once any font has one.
  Font label{21}, headline{32}, missing{0};
  assert(!text_icons::bound);
  text_icons::bind<Font>({&missing}, {});
  assert(!text_icons::bound && missing.fallback == nullptr);
  text_icons::bind<Font>({&label, nullptr, &headline}, {&big, &mini, &watch});
  assert(text_icons::bound && label.fallback == &watch && headline.fallback == &mini);
  // A font is never its own fallback: LVGL would walk that ring for ever at a character neither has.
  text_icons::bound = false;
  text_icons::bind<Font>({&watch}, {&watch});
  assert(!text_icons::bound && watch.fallback == nullptr);
  std::puts("text_icons: ok");
  return 0;
}
