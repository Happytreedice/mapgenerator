import random
import unittest
from collections import deque

from dungeon_generator import GeneratorSettings, ProceduralLevelGenerator, TileType


def neighbors4(x, y, w, h):
    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        nx, ny = x + dx, y + dy
        if 0 <= nx < w and 0 <= ny < h:
            yield nx, ny


class GeneratorTests(unittest.TestCase):
    def test_cave_and_dungeon_have_entrance_and_exit(self):
        random.seed(12345)
        for loc_type in ("cave", "dungeon"):
            gen = ProceduralLevelGenerator(width=60, height=60, loc_type=loc_type)
            gen.generate()

            flat = [tile for row in gen.grid for tile in row]
            self.assertIn(TileType.ENTRANCE, flat, f"{loc_type} must contain entrance")
            self.assertIn(TileType.EXIT, flat, f"{loc_type} must contain exit")

    def test_cave_and_dungeon_have_void_outside_walls(self):
        random.seed(7)
        for loc_type in ("cave", "dungeon"):
            gen = ProceduralLevelGenerator(width=60, height=60, loc_type=loc_type)
            gen.generate()

            flat = [tile for row in gen.grid for tile in row]
            self.assertIn(TileType.VOID, flat, f"{loc_type} must contain outside void")

            # Пол и пустота не должны соприкасаться по 4-соседству
            for y in range(gen.height):
                for x in range(gen.width):
                    if gen.grid[y][x] in (TileType.FLOOR, TileType.ENTRANCE, TileType.EXIT):
                        for nx, ny in neighbors4(x, y, gen.width, gen.height):
                            self.assertNotEqual(
                                gen.grid[ny][nx],
                                TileType.VOID,
                                f"{loc_type}: floor cell touches outside void at {(x, y)}"
                            )

    def test_street_has_at_least_four_house_entrances(self):
        random.seed(999)
        gen = ProceduralLevelGenerator(width=80, height=80, loc_type="street")
        gen.generate()

        entrance_count = sum(
            1 for row in gen.grid for tile in row if tile == TileType.ENTRANCE
        )
        self.assertGreaterEqual(entrance_count, 4, "street must contain at least 4 houses/entrances")

    def test_river_touches_two_borders(self):
        random.seed(2026)
        gen = ProceduralLevelGenerator(width=70, height=70, loc_type="forest")
        gen.generate()
        gen.add_river_and_bridges(river_enabled=True)

        border_cells = []
        for x in range(gen.width):
            border_cells.append((x, 0))
            border_cells.append((x, gen.height - 1))
        for y in range(1, gen.height - 1):
            border_cells.append((0, y))
            border_cells.append((gen.width - 1, y))

        border_water = 0
        for x, y in border_cells:
            if gen.grid[y][x] == TileType.WATER:
                border_water += 1

        self.assertGreaterEqual(border_water, 2, "river should start and end at map borders")

    def test_river_path_is_connected_between_borders(self):
        random.seed(42)
        gen = ProceduralLevelGenerator(width=70, height=70, loc_type="meadow")
        gen.generate()
        gen.add_river_and_bridges(river_enabled=True)

        river_like = {TileType.WATER, TileType.BRIDGE}
        border_points = []
        for x in range(gen.width):
            if gen.grid[0][x] in river_like:
                border_points.append((x, 0))
            if gen.grid[gen.height - 1][x] in river_like:
                border_points.append((x, gen.height - 1))
        for y in range(1, gen.height - 1):
            if gen.grid[y][0] in river_like:
                border_points.append((0, y))
            if gen.grid[y][gen.width - 1] in river_like:
                border_points.append((gen.width - 1, y))

        self.assertGreaterEqual(len(border_points), 2, "river path should reach at least two borders")

        start = border_points[0]
        queue = deque([start])
        visited = {start}
        reached_border = {start}

        while queue:
            x, y = queue.popleft()
            for nx, ny in neighbors4(x, y, gen.width, gen.height):
                if (nx, ny) in visited:
                    continue
                if gen.grid[ny][nx] not in river_like:
                    continue
                visited.add((nx, ny))
                queue.append((nx, ny))
                if nx in (0, gen.width - 1) or ny in (0, gen.height - 1):
                    reached_border.add((nx, ny))

        self.assertGreaterEqual(len(reached_border), 2, "river connectivity across borders is broken")

    def test_settings_validation_and_defaults(self):
        raw = {
            "width": "5",  # invalid (<10), fallback
            "height": "80",
            "location_type": "house",
            "is_isometric": "yes",
            "river_enabled": "1",
            "asset_path": " assets ",
            "seed": "123",
            "asset_mapping_path": " custom.json "
        }
        settings = GeneratorSettings.from_dict(raw)

        self.assertEqual(settings.width, 30)
        self.assertEqual(settings.height, 80)
        self.assertEqual(settings.location_type, "house")
        self.assertTrue(settings.is_isometric)
        self.assertTrue(settings.river_enabled)
        self.assertEqual(settings.asset_path, "assets")
        self.assertEqual(settings.seed, 123)
        self.assertEqual(settings.asset_mapping_path, "custom.json")


if __name__ == "__main__":
    unittest.main()
