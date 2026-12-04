// clang++ -std=c++17 -Wall -Wextra -Werror -I. tests/test_vacuum_tile.cpp -o /tmp/test_vacuum_tile && /tmp/test_vacuum_tile
// A robot vacuum's larger tile (vacuum_tile.h): the line at the bottom with the keys at its right, the ground over it
// out to the card's edges, the rooms as icons in even rows with a last "+N", the rooms as words beside or under a map,
// the routines as words, how far a run is on the seam, what gives way on a narrow tile, and what a tap lands on.
#include "../components/smart_display/vacuum_tile.h"
#include "../components/smart_display/vacuum_model.h"
#include <cassert>
#include <cstdio>
#include <string>

using namespace vacuum_tile;

// Roboto, roughly: half a size per letter, as the editor estimates without a canvas.
static Measure measure(int label, int small) {
  Measure m;
  m.line[LABEL] = label * 1172 / 1000;
  m.line[SMALL] = small * 1172 / 1000;
  m.line[MINI] = 30;
  m.line[ICON] = 49;
  m.line[WATCH_ICON] = 21;
  m.circle = 54;
  m.width = [label, small](Face f, const std::string &s) {
    const int size = f == LABEL ? label : f == SMALL ? small : f == MINI ? 26 : f == ICON ? 42 : 18;
    return static_cast<int>(s.size()) * size * 55 / 100;
  };
  return m;
}
static const std::vector<std::string> ROOMS = {"Kitchen", "Living room", "Hallway", "Bedroom", "Office", "Bathroom"};
static const std::vector<std::string> ROUTINES = {"After dinner", "Daily clean", "Deep clean", "Empty the bin", "Mop the kitchen"};
static Input input(const std::string &face, int w, int h) {
  Input in;
  in.face = face; in.width = w; in.height = h;
  in.rooms = ROOMS; in.routines = ROUTINES; in.map = true;
  in.state = "docked"; in.battery = 100; in.second = false;
  return in;
}
static bool within(const Box &b, const Box &o) { return b.x >= o.x && b.y >= o.y && b.x + b.w <= o.x + o.w && b.y + b.h <= o.y + o.h; }

int main() {
  // The Guition's look (170 dpi, standard): a 2x2 of its 2x3 grid.
  ui::configure(170, "standard");
  const Measure me = measure(18, 16);
  // The line is the same on every face: at the bottom, the first key at its right end, the ground from the card's
  // edge down to it.
  for (const char *face : {"map", "rooms", "routines", "map_rooms"}) {
    const Layout l = plan(me, input(face, 424, 223));
    assert(l.foot.y + l.foot.h == 223 && l.foot.w == 424);
    assert(l.first.x + l.first.w == 424 && within(l.first, l.foot) && l.second.empty());
    assert(l.hero.x == -12 && l.hero.y == -12 && l.hero.w == 424 + 24 && l.hero.y + l.hero.h == l.foot.y - 12);
    assert(!l.circle.empty() && l.battery && l.text.x > l.circle.w && l.text.x + l.text.w < l.first.x);
    assert(l.seam.empty());
  }
  // Rooms: all six as icons, three and three, a disc over a name, inside the ground.
  {
    const Layout l = plan(me, input("rooms", 424, 223));
    assert(l.rooms.size() == ROOMS.size() && l.more.empty() && !l.words);
    for (const auto &r : l.rooms) assert(within(r, l.inner));
    assert(l.rooms[0].y == l.rooms[2].y && l.rooms[3].y > l.rooms[0].y);
    assert(l.room_circle >= me.line[MINI] && l.room_circle <= l.rooms[0].h - me.line[SMALL]);
    assert(hit(l, l.first.x + l.first.w / 2, l.first.y + l.first.h / 2).kind == HIT_FIRST);
    const Hit r = hit(l, l.rooms[4].x + 2, l.rooms[4].y + 2);
    assert(r.kind == HIT_ROOM && r.arg == 4);
    // Beside the keys and the rooms the tap is the card's own.
    assert(hit(l, l.text.x + 2, l.foot.y + 2).kind == HIT_NONE);
  }
  // The map alone: the whole ground, and a word that opens the rooms left of the keys.
  {
    Input in = input("map", 424, 223);
    in.pill = "By area";
    const Layout l = plan(me, in);
    assert(l.map.x == l.inner.x && l.map.w == l.inner.w && l.map.h == l.inner.h);
    assert(!l.pill.empty() && l.pill.x + l.pill.w < l.first.x && l.text.x + l.text.w < l.pill.x);
    assert(hit(l, l.pill.x + 2, l.pill.y + 2).kind == HIT_PILL);
    // While it cleans a second key stands between them, and how far it is lies on the seam.
    in.state = "cleaning"; in.second = true; in.progress = 42;
    const Layout c = plan(me, in);
    assert(!c.second.empty() && c.second.x + c.second.w < c.first.x && c.second.y == c.first.y);
    assert(!c.seam.empty() && c.seam.x == c.hero.x && c.seam.w == c.hero.w && c.seam.y + c.seam.h == c.hero.y + c.hero.h);
    assert(c.seam_fill == c.seam.w * 42 / 100);
    // The map keeps its place whatever the robot does: the app paints it at that size.
    assert(c.map.w == l.map.w && c.map.h == l.map.h);
  }
  // The map with the rooms on a low tile: the map at the left, the rooms as words beside it.
  {
    const Layout l = plan(me, input("map_rooms", 424, 223));
    assert(!l.map.empty() && l.words && !l.rooms.empty());
    for (const auto &r : l.rooms) assert(r.x >= l.map.x + l.map.w && within(r, l.inner));
    assert(l.rooms.size() + static_cast<size_t>(l.more.count) == ROOMS.size());
  }
  // On the whole page of the Guition: the map over the rooms as icons, all six, three and three.
  {
    const Layout l = plan(me, input("map_rooms", 424, 353));
    assert(!l.map.empty() && !l.words && l.rooms.size() == ROOMS.size() && l.more.empty());
    assert(l.rooms[0].y == l.rooms[2].y && l.rooms[3].y > l.rooms[0].y && l.map.h >= ui::mm(16));
    for (const auto &r : l.rooms) assert(r.y >= l.map.y + l.map.h && within(r, l.inner));
  }
  // A 7-inch's 4x2 (170 dpi): wide and low, so every room stands as an icon in one row beside the map.
  {
    const Layout l = plan(me, input("map_rooms", 968, 218));
    assert(!l.map.empty() && !l.words && l.rooms.size() == ROOMS.size() && l.rooms.front().y == l.rooms.back().y);
    assert(l.rooms.front().x >= l.map.x + l.map.w);
  }
  // A 10-inch's 3x3 (149 dpi): room for the word, the second key and the first beside the name.
  ui::configure(149, "standard");
  {
    const Measure big = measure(16, 14);
    Input in = input("map", 725, 399);
    in.pill = "By area"; in.state = "cleaning"; in.second = true; in.progress = 7;
    const Layout l = plan(big, in);
    assert(!l.pill.empty() && !l.second.empty() && l.pill.x + l.pill.w < l.second.x && l.second.x + l.second.w < l.first.x);
  }
  ui::configure(170, "standard");
  // A narrow tile: the word goes first, then the robot's icon with the battery; the name, the state and the keys stay.
  {
    Input in = input("map", 424, 223);
    in.pill = "By area"; in.state = "cleaning"; in.second = true;
    assert(plan(me, in).pill.empty() && !plan(me, in).circle.empty());
    in.width = 194;
    const Layout l = plan(me, in);
    assert(l.pill.empty() && l.circle.empty() && !l.battery && l.text.x == 0 && l.text.w > 0);
    assert(!l.second.empty() && l.first.x + l.first.w == 194);
  }
  // Rooms that do not all fit: a last place says how many more, and it opens the card.
  {
    const Layout l = plan(me, input("rooms", 200, 223));
    assert(!l.more.empty() && l.more.count + static_cast<int>(l.rooms.size()) == static_cast<int>(ROOMS.size()));
    assert(hit(l, l.more.x + 2, l.more.y + 2).kind == HIT_MORE);
  }
  // Routines: words, and the rest behind "+N"; one place shows the first routine, never a "+N" alone.
  {
    const Layout l = plan(me, input("routines", 424, 223));
    assert(!l.routines.empty());
    assert(l.routines.size() + static_cast<size_t>(l.routines_more.count) == ROUTINES.size());
    for (const auto &r : l.routines) assert(within(r, l.inner));
    int one_place = 0;
    for (int w = 150; w <= 500; w += 10)
      for (int h = 120; h <= 300; h += 10) {
        const Layout s = plan(me, input("routines", w, h));
        assert(s.routines_more.empty() || !s.routines.empty());
        one_place += s.routines.size() == 1 && s.routines_more.empty();
      }
    assert(one_place > 0);
  }
  // A robot that cleans by area but has no room linked yet: the ground stands empty for the card's words.
  {
    Input in = input("rooms", 424, 223);
    in.rooms.clear();
    const Layout l = plan(me, in);
    assert(l.rooms.empty() && l.more.empty() && !l.inner.empty());
  }
  // A tile too low for a ground: the line alone, in the middle, without the word.
  {
    Input in = input("map", 424, 93);
    in.pill = "By area";
    const Layout l = plan(me, in);
    assert(l.hero.empty() && l.map.empty() && l.pill.empty() && l.foot.y == (93 - l.foot.h) / 2);
  }
  // A low card that keeps 2 px of padding over its content: the ground starts at the card's edge there, never past it,
  // and its content keeps a padding inside it.
  {
    Input in = input("map", 302, 200);
    in.pad = 8; in.pad_top = 2;
    const Layout l = plan(me, in);
    assert(l.hero.x == -8 && l.hero.y == -2 && l.hero.y + l.hero.h == l.foot.y - 8);
    assert(l.inner.y == l.hero.y + 8 && l.inner.y + l.inner.h == l.hero.y + l.hero.h - 8 && l.map.y == l.inner.y);
  }
  // The tile's second key: the card's, without Dock while the robot stands in its dock.
  {
    using namespace vacuum_model;
    const Can roborock = can(tile_catalogue::vacuum::START | tile_catalogue::vacuum::PAUSE | tile_catalogue::vacuum::STOP |
                             tile_catalogue::vacuum::RETURN_HOME);
    assert(second_key("docked", roborock) == Key::DOCK && tile_second_key("docked", roborock) == Key::NONE);
    assert(tile_second_key("idle", roborock) == Key::DOCK && tile_second_key("cleaning", roborock) == Key::DOCK);
    assert(tile_second_key("returning", roborock) == Key::STOP);
  }
  std::puts("vacuum tile: ok");
  return 0;
}
