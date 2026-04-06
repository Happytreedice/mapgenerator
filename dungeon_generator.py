import random
import json
import os
from datetime import datetime
from dataclasses import dataclass
from enum import IntEnum
from collections import deque

# Пытаемся импортировать библиотеку для генерации изображений
try:
    from PIL import Image, ImageDraw
    PILLOW_INSTALLED = True
except ImportError:
    PILLOW_INSTALLED = False

class TileType(IntEnum):
    FLOOR = 0
    WALL = 1
    VOID = 2
    ENTRANCE = 3
    EXIT = 4
    WATER = 5
    BRIDGE = 6
    WINDOW = 7


SUPPORTED_LOCATION_TYPES = {"dungeon", "cave", "forest", "meadow", "street", "house", "building"}

DEFAULT_WALL_TEXTURE_MAP = {
    "pillar": ["Pillar 1.jpg", "Pillar 2.jpg", "Pillar Small 1.jpg", "Pillar Small 2.jpg"],
    "hall_end_n": ["2x2 - Hallway End.jpg", "3x3 - Hall End.jpg"],
    "hall_end_e": ["2x2 - Hallway End.jpg", "3x3 - Hall End.jpg"],
    "hall_end_s": ["2x2 - Hallway End.jpg", "3x3 - Hall End.jpg"],
    "hall_end_w": ["2x2 - Hallway End.jpg", "3x3 - Hall End.jpg"],
    "hallway_vertical": ["2x2 - Hallway.jpg", "3x3 - Hallway.jpg", "1x1 - Wall.jpg"],
    "hallway_horizontal": ["2x2 - Hallway.jpg", "3x3 - Hallway.jpg", "1x1 - Wall.jpg"],
    "corner_outer_ne": ["1x1 - Corner 1.jpg", "1x1 - Corner 2.jpg", "2x2 - Corner Side.jpg", "3x3 - Corner Side.jpg"],
    "corner_outer_nw": ["1x1 - Corner 1.jpg", "1x1 - Corner 2.jpg", "2x2 - Corner Side.jpg", "3x3 - Corner Side.jpg"],
    "corner_outer_se": ["1x1 - Corner 1.jpg", "1x1 - Corner 2.jpg", "2x2 - Corner Side.jpg", "3x3 - Corner Side.jpg"],
    "corner_outer_sw": ["1x1 - Corner 1.jpg", "1x1 - Corner 2.jpg", "2x2 - Corner Side.jpg", "3x3 - Corner Side.jpg"],
    "corner_inner_ne": ["2x2 - Corners Cross Section.jpg", "3x3 - Corners Cross Section.jpg", "3x3 - Corner Inwards.jpg"],
    "corner_inner_nw": ["2x2 - Corners Cross Section.jpg", "3x3 - Corners Cross Section.jpg", "3x3 - Corner Inwards.jpg"],
    "corner_inner_se": ["2x2 - Corners Cross Section.jpg", "3x3 - Corners Cross Section.jpg", "3x3 - Corner Inwards.jpg"],
    "corner_inner_sw": ["2x2 - Corners Cross Section.jpg", "3x3 - Corners Cross Section.jpg", "3x3 - Corner Inwards.jpg"],
    "t_n": ["2x2 - Hallway T-Section.jpg", "3x3 - Hallway T-Section.jpg", "2x2 - Protruding Edge.jpg", "3x3 - Protruding Edge.jpg"],
    "t_e": ["2x2 - Hallway T-Section.jpg", "3x3 - Hallway T-Section.jpg", "2x3 - Protruding Edge.jpg"],
    "t_s": ["2x2 - Hallway T-Section.jpg", "3x3 - Hallway T-Section.jpg", "2x2 - Protruding Edge.jpg"],
    "t_w": ["2x2 - Hallway T-Section.jpg", "3x3 - Hallway T-Section.jpg", "2x3 - Protruding Edge.jpg"],
    "cross": ["2x2 - Corners 2.jpg", "2x2 - Corners 1.jpg", "3x3 - Corners 1.jpg", "3x3 - Corners 2.jpg", "3x3 - Corners 3.jpg"]
}


@dataclass
class GeneratorSettings:
    width: int = 30
    height: int = 30
    location_type: str = "forest"
    is_isometric: bool = False
    asset_path: str = "assets/"
    river_enabled: bool = False
    seed: int | None = None
    asset_mapping_path: str = "assets_mapping.json"

    @staticmethod
    def _to_bool(value, default=False):
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"true", "1", "yes", "on"}:
                return True
            if normalized in {"false", "0", "no", "off"}:
                return False
        return default

    @classmethod
    def from_dict(cls, raw):
        settings = cls()
        if not isinstance(raw, dict):
            return settings

        try:
            width = int(raw.get("width", settings.width))
            if width >= 10:
                settings.width = width
        except (TypeError, ValueError):
            pass

        try:
            height = int(raw.get("height", settings.height))
            if height >= 10:
                settings.height = height
        except (TypeError, ValueError):
            pass

        loc_type = str(raw.get("location_type", settings.location_type)).lower()
        if loc_type in SUPPORTED_LOCATION_TYPES:
            settings.location_type = loc_type

        settings.is_isometric = cls._to_bool(raw.get("is_isometric", settings.is_isometric), settings.is_isometric)
        settings.river_enabled = cls._to_bool(raw.get("river_enabled", settings.river_enabled), settings.river_enabled)

        asset_path = str(raw.get("asset_path", settings.asset_path)).strip()
        if asset_path:
            settings.asset_path = asset_path

        mapping_path = str(raw.get("asset_mapping_path", settings.asset_mapping_path)).strip()
        if mapping_path:
            settings.asset_mapping_path = mapping_path

        seed_value = raw.get("seed", settings.seed)
        if seed_value in ("", None):
            settings.seed = None
        else:
            try:
                settings.seed = int(seed_value)
            except (TypeError, ValueError):
                settings.seed = None

        return settings

    def to_dict(self):
        return {
            "width": self.width,
            "height": self.height,
            "location_type": self.location_type,
            "is_isometric": self.is_isometric,
            "asset_path": self.asset_path,
            "river_enabled": self.river_enabled,
            "seed": self.seed,
            "asset_mapping_path": self.asset_mapping_path
        }


class ProceduralLevelGenerator:
    TILE_FLOOR = TileType.FLOOR
    TILE_WALL = TileType.WALL
    TILE_VOID = TileType.VOID
    TILE_ENTRANCE = TileType.ENTRANCE
    TILE_EXIT = TileType.EXIT
    TILE_WATER = TileType.WATER
    TILE_BRIDGE = TileType.BRIDGE
    TILE_WINDOW = TileType.WINDOW

    def __init__(self, width=40, height=40, loc_type="dungeon", wall_texture_map=None):
        """
        Инициализация генератора.
        :param width: Ширина сетки (в тайлах)
        :param height: Высота сетки (в тайлах)
        :param loc_type: Тип локации ('dungeon', 'cave', 'forest', 'meadow')
        """
        self.width = width
        self.height = height
        self.loc_type = loc_type.lower()
        self.wall_texture_map = wall_texture_map or DEFAULT_WALL_TEXTURE_MAP
        # 0=пол, 1=стена, 2=пустота, 3=вход, 4=выход, 5=вода, 6=мост, 7=окно
        self.grid = [[self.TILE_WALL for _ in range(width)] for _ in range(height)]
        
    def generate(self):
        if self.loc_type == "dungeon":
            self._generate_dungeon()
        elif self.loc_type == "cave":
            self._generate_cave()
        elif self.loc_type == "forest":
            self._generate_outdoors(density=0.35) # Больше деревьев
        elif self.loc_type == "meadow":
            self._generate_outdoors(density=0.05) # Почти пусто
        elif self.loc_type == "street":
            self._generate_street()
        elif self.loc_type in ("house", "building"):
            self._generate_house()
        else:
            print(f"Неизвестный тип локации: {self.loc_type}. Используется dungeon.")
            self._generate_dungeon()
            
    def _generate_dungeon(self):
        """Генерация подземелья (Комнаты и коридоры)."""
        self.grid = [[self.TILE_VOID for _ in range(self.width)] for _ in range(self.height)]
        rooms = []
        num_rooms = random.randint(10, 20)
        
        for _ in range(num_rooms):
            rw = random.randint(4, 8)
            rh = random.randint(4, 8)
            rx = random.randint(1, self.width - rw - 1)
            ry = random.randint(1, self.height - rh - 1)
            
            overlap = False
            for r in rooms:
                if (rx < r['x'] + r['w'] + 1 and rx + rw + 1 > r['x'] and
                    ry < r['y'] + r['h'] + 1 and ry + rh + 1 > r['y']):
                    overlap = True
                    break
            
            if not overlap:
                rooms.append({'x': rx, 'y': ry, 'w': rw, 'h': rh})
                for y in range(ry, ry + rh):
                    for x in range(rx, rx + rw):
                        self.grid[y][x] = 0
                        
        for i in range(1, len(rooms)):
            r1 = rooms[i - 1]
            r2 = rooms[i]
            c1_x, c1_y = r1['x'] + r1['w'] // 2, r1['y'] + r1['h'] // 2
            c2_x, c2_y = r2['x'] + r2['w'] // 2, r2['y'] + r2['h'] // 2
            
            if random.choice([True, False]):
                self._dig_corridor(c1_x, c2_x, c1_y, True)  
                self._dig_corridor(c1_y, c2_y, c2_x, False) 
            else:
                self._dig_corridor(c1_y, c2_y, c1_x, False) 
                self._dig_corridor(c1_x, c2_x, c2_y, True)  

        self._finalize_enclosed_layout()
        self._place_entrance_exit()

    def _dig_corridor(self, start, end, static_coord, is_horizontal):
        step = 1 if start < end else -1
        for i in range(start, end + step, step):
            if is_horizontal:
                if 0 <= static_coord < self.height and 0 <= i < self.width:
                    self.grid[static_coord][i] = self.TILE_FLOOR
                if 0 <= static_coord + 1 < self.height and 0 <= i < self.width:
                    self.grid[static_coord+1][i] = self.TILE_FLOOR
            else:
                if 0 <= i < self.height and 0 <= static_coord < self.width:
                    self.grid[i][static_coord] = self.TILE_FLOOR
                if 0 <= i < self.height and 0 <= static_coord + 1 < self.width:
                    self.grid[i][static_coord+1] = self.TILE_FLOOR

    def _generate_cave(self):
        """Генерация пещер клеточными автоматами."""
        cave_grid = [[self.TILE_WALL for _ in range(self.width)] for _ in range(self.height)]
        for y in range(self.height):
            for x in range(self.width):
                if x == 0 or y == 0 or x == self.width - 1 or y == self.height - 1:
                    cave_grid[y][x] = self.TILE_WALL
                else:
                    cave_grid[y][x] = self.TILE_WALL if random.random() < 0.45 else self.TILE_FLOOR
                    
        for _ in range(4):
            new_grid = [[self.TILE_WALL for _ in range(self.width)] for _ in range(self.height)]
            for y in range(1, self.height - 1):
                for x in range(1, self.width - 1):
                    walls = self._count_alive_neighbors(cave_grid, x, y)
                    if walls >= 5:
                        new_grid[y][x] = self.TILE_WALL
                    elif walls <= 2:
                        new_grid[y][x] = self.TILE_FLOOR
                    else:
                        new_grid[y][x] = cave_grid[y][x]
            cave_grid = new_grid

        self.grid = cave_grid
        self._ensure_connectivity()
        self._finalize_enclosed_layout()
        self._place_entrance_exit()

    def _ensure_connectivity(self):
        """Гарантирует связность пещеры."""
        visited = [[False for _ in range(self.width)] for _ in range(self.height)]
        regions = []

        for y in range(self.height):
            for x in range(self.width):
                if self.grid[y][x] == self.TILE_FLOOR and not visited[y][x]:
                    region = []
                    queue = deque([(x, y)])
                    visited[y][x] = True
                    while queue:
                        cx, cy = queue.popleft()
                        region.append((cx, cy))
                        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                            nx, ny = cx + dx, cy + dy
                            if 0 <= nx < self.width and 0 <= ny < self.height:
                                if self.grid[ny][nx] == self.TILE_FLOOR and not visited[ny][nx]:
                                    visited[ny][nx] = True
                                    queue.append((nx, ny))
                    regions.append(region)

        if regions:
            regions.sort(key=len, reverse=True)
            for region in regions[1:]:
                for rx, ry in region:
                    self.grid[ry][rx] = self.TILE_WALL

    def _count_alive_neighbors(self, grid, x, y):
        count = 0
        for i in [-1, 0, 1]:
            for j in [-1, 0, 1]:
                if i == 0 and j == 0:
                    continue
                if grid[y + j][x + i] == self.TILE_WALL:
                    count += 1
        return count

    def _is_walkable(self, tile_type):
        return tile_type in (self.TILE_FLOOR, self.TILE_ENTRANCE, self.TILE_EXIT, self.TILE_BRIDGE)

    def _is_solid(self, tile_type):
        return tile_type in (self.TILE_WALL, self.TILE_WINDOW)

    def _finalize_enclosed_layout(self):
        """Для cave/dungeon: снаружи пустота, у пола формируются стены."""
        floor_cells = {(x, y) for y in range(self.height) for x in range(self.width) if self.grid[y][x] == self.TILE_FLOOR}
        new_grid = [[self.TILE_VOID for _ in range(self.width)] for _ in range(self.height)]
        for x, y in floor_cells:
            new_grid[y][x] = self.TILE_FLOOR
            for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nx, ny = x + dx, y + dy
                if 0 <= nx < self.width and 0 <= ny < self.height and new_grid[ny][nx] == self.TILE_VOID:
                    new_grid[ny][nx] = self.TILE_WALL
        self.grid = new_grid

    def _pick_floor_cell(self):
        floor_cells = [(x, y) for y in range(self.height) for x in range(self.width) if self.grid[y][x] == self.TILE_FLOOR]
        if not floor_cells:
            return None
        return random.choice(floor_cells)

    def _place_entrance_exit(self):
        floor_cells = [(x, y) for y in range(self.height) for x in range(self.width) if self.grid[y][x] == self.TILE_FLOOR]
        if len(floor_cells) < 2:
            return

        entrance = random.choice(floor_cells)
        exit_pos = max(
            floor_cells,
            key=lambda p: abs(p[0] - entrance[0]) + abs(p[1] - entrance[1])
        )
        ex, ey = entrance
        xx, xy = exit_pos
        self.grid[ey][ex] = self.TILE_ENTRANCE
        self.grid[xy][xx] = self.TILE_EXIT

    def _generate_street(self):
        """Генерация уличной карты с несколькими домами."""
        self.grid = [[self.TILE_FLOOR for _ in range(self.width)] for _ in range(self.height)]

        # Основные дороги крестом
        main_x = self.width // 2
        main_y = self.height // 2
        for y in range(self.height):
            self.grid[y][main_x] = self.TILE_FLOOR
        for x in range(self.width):
            self.grid[main_y][x] = self.TILE_FLOOR

        houses = []
        attempts = 0
        while len(houses) < 4 and attempts < 300:
            attempts += 1
            w = random.randint(4, 8)
            h = random.randint(4, 8)
            if w * h < 16:
                continue
            x = random.randint(1, self.width - w - 2)
            y = random.randint(1, self.height - h - 2)
            rect = (x, y, w, h)
            overlaps = False
            for hx, hy, hw, hh in houses:
                if x < hx + hw + 2 and x + w + 2 > hx and y < hy + hh + 2 and y + h + 2 > hy:
                    overlaps = True
                    break
            if overlaps:
                continue
            houses.append(rect)
            self._draw_house_rect(x, y, w, h)

        # Добавляем входы в дома со стороны ближайшей дороги
        for x, y, w, h in houses:
            candidates = [(x + w // 2, y), (x + w // 2, y + h - 1), (x, y + h // 2), (x + w - 1, y + h // 2)]
            door_x, door_y = min(candidates, key=lambda p: abs(p[0] - main_x) + abs(p[1] - main_y))
            self.grid[door_y][door_x] = self.TILE_ENTRANCE

    def _draw_house_rect(self, x, y, w, h):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                is_border = xx == x or yy == y or xx == x + w - 1 or yy == y + h - 1
                self.grid[yy][xx] = self.TILE_WALL if is_border else self.TILE_FLOOR

    def _generate_house(self):
        """Генерация карты дома: комнаты, окна, вход/выход."""
        self.grid = [[self.TILE_VOID for _ in range(self.width)] for _ in range(self.height)]
        margin = 2
        x0, y0 = margin, margin
        w = max(8, self.width - margin * 2)
        h = max(8, self.height - margin * 2)
        w = min(w, self.width - margin * 2)
        h = min(h, self.height - margin * 2)

        # Внешний контур дома
        self._draw_house_rect(x0, y0, w, h)

        # Деление на комнаты (простые перегородки)
        split_x = x0 + w // 2
        split_y = y0 + h // 2
        for yy in range(y0 + 1, y0 + h - 1):
            self.grid[yy][split_x] = self.TILE_WALL
        for xx in range(x0 + 1, x0 + w - 1):
            self.grid[split_y][xx] = self.TILE_WALL

        # Проемы между комнатами
        self.grid[split_y][x0 + w // 4] = self.TILE_FLOOR
        self.grid[split_y][x0 + (w * 3) // 4] = self.TILE_FLOOR
        self.grid[y0 + h // 4][split_x] = self.TILE_FLOOR
        self.grid[y0 + (h * 3) // 4][split_x] = self.TILE_FLOOR

        # Окна на внешних стенах
        window_positions = [
            (x0 + w // 3, y0), (x0 + (w * 2) // 3, y0),
            (x0 + w // 3, y0 + h - 1), (x0 + (w * 2) // 3, y0 + h - 1),
            (x0, y0 + h // 3), (x0, y0 + (h * 2) // 3),
            (x0 + w - 1, y0 + h // 3), (x0 + w - 1, y0 + (h * 2) // 3),
        ]
        for wx, wy in window_positions:
            if 0 <= wx < self.width and 0 <= wy < self.height and self.grid[wy][wx] == self.TILE_WALL:
                self.grid[wy][wx] = self.TILE_WINDOW

        # Вход и выход
        entry = (x0 + w // 2, y0 + h - 1)
        exit_p = (x0 + w // 2, y0)
        self.grid[entry[1]][entry[0]] = self.TILE_ENTRANCE
        self.grid[exit_p[1]][exit_p[0]] = self.TILE_EXIT

    def add_river_and_bridges(self, river_enabled=False):
        if not river_enabled:
            return
        self._add_river()
        self._place_bridges()

    def _add_river(self):
        """Река должна начинаться и заканчиваться на границе карты."""
        side_from = random.choice(["left", "right", "top", "bottom"])
        opposite = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}[side_from]

        if side_from in ("left", "right"):
            y = random.randint(1, self.height - 2)
            x = 0 if side_from == "left" else self.width - 1
            target_x = self.width - 1 if opposite == "right" else 0
            target_y = random.randint(1, self.height - 2)
        else:
            x = random.randint(1, self.width - 2)
            y = 0 if side_from == "top" else self.height - 1
            target_y = self.height - 1 if opposite == "bottom" else 0
            target_x = random.randint(1, self.width - 2)

        # Строим гарантированно связный путь от старта к цели.
        while True:
            self.grid[y][x] = self.TILE_WATER
            if x == target_x and y == target_y:
                break

            dx_target = 0 if x == target_x else (1 if target_x > x else -1)
            dy_target = 0 if y == target_y else (1 if target_y > y else -1)

            if side_from in ("left", "right"):
                # Горизонтальное течение с небольшими вертикальными колебаниями.
                if random.random() < 0.30 and dy_target != 0:
                    nx, ny = x, y + dy_target
                else:
                    nx, ny = x + dx_target, y
            else:
                # Вертикальное течение с небольшими горизонтальными колебаниями.
                if random.random() < 0.30 and dx_target != 0:
                    nx, ny = x + dx_target, y
                else:
                    nx, ny = x, y + dy_target

            x = max(0, min(self.width - 1, nx))
            y = max(0, min(self.height - 1, ny))

    def _place_bridges(self):
        """Если река включена, разрешаем мосты через узкие пересечения с проходимыми зонами."""
        for y in range(1, self.height - 1):
            for x in range(1, self.width - 1):
                if self.grid[y][x] != self.TILE_WATER:
                    continue
                left_walk = self._is_walkable(self.grid[y][x - 1])
                right_walk = self._is_walkable(self.grid[y][x + 1])
                up_walk = self._is_walkable(self.grid[y - 1][x])
                down_walk = self._is_walkable(self.grid[y + 1][x])
                if (left_walk and right_walk) or (up_walk and down_walk):
                    if random.random() < 0.35:
                        self.grid[y][x] = self.TILE_BRIDGE

    def _wall_variant(self, x, y):
        """Классифицирует стены: углы, коридоры, перекрестки и пр."""
        n = y > 0 and self._is_solid(self.grid[y - 1][x])
        e = x < self.width - 1 and self._is_solid(self.grid[y][x + 1])
        s = y < self.height - 1 and self._is_solid(self.grid[y + 1][x])
        w = x > 0 and self._is_solid(self.grid[y][x - 1])

        ne = y > 0 and x < self.width - 1 and self._is_solid(self.grid[y - 1][x + 1])
        nw = y > 0 and x > 0 and self._is_solid(self.grid[y - 1][x - 1])
        se = y < self.height - 1 and x < self.width - 1 and self._is_solid(self.grid[y + 1][x + 1])
        sw = y < self.height - 1 and x > 0 and self._is_solid(self.grid[y + 1][x - 1])

        card = sum([n, e, s, w])
        if card == 0:
            return "pillar"
        if card == 1:
            if n:
                return "hall_end_s"
            if e:
                return "hall_end_w"
            if s:
                return "hall_end_n"
            return "hall_end_e"
        if card == 2:
            if n and s:
                return "hallway_vertical"
            if e and w:
                return "hallway_horizontal"
            if n and e:
                return "corner_outer_ne"
            if e and s:
                return "corner_outer_se"
            if s and w:
                return "corner_outer_sw"
            return "corner_outer_nw"
        if card == 3:
            if not n:
                return "t_n"
            if not e:
                return "t_e"
            if not s:
                return "t_s"
            return "t_w"
        if not (ne and nw and se and sw):
            if not ne:
                return "corner_inner_ne"
            if not nw:
                return "corner_inner_nw"
            if not se:
                return "corner_inner_se"
            if not sw:
                return "corner_inner_sw"
        return "cross"

    def _resolve_texture(self, primary_path, fallback_paths):
        if os.path.exists(primary_path):
            return primary_path
        for path in fallback_paths:
            if os.path.exists(path):
                return path
        return primary_path

    def _wall_texture_candidates(self, base_dir, variant):
        sample_files = self.wall_texture_map.get(variant, [])
        candidates = [os.path.join(base_dir, "wall", f"{variant}.jpg"), os.path.join(base_dir, "wall", f"{variant}.png")]
        candidates.extend(os.path.join(base_dir, "wall", sample) for sample in sample_files)
        candidates.extend([os.path.join(base_dir, "wall", "1x1 - Wall.jpg"), os.path.join(base_dir, "wall", "1.png"), os.path.join(base_dir, "wall", "1.jpg")])
        return candidates

    def _generate_outdoors(self, density):
        """Генерация открытых пространств (луг, лес)."""
        self.grid = [[self.TILE_FLOOR for _ in range(self.width)] for _ in range(self.height)]
        for y in range(self.height):
            for x in range(self.width):
                if random.random() < density:
                    self.grid[y][x] = self.TILE_WALL
                elif x > 0 and self.grid[y][x-1] == self.TILE_WALL and random.random() < 0.5:
                    self.grid[y][x] = self.TILE_WALL

    def export_ascii_map(self, filename="map_ascii.txt"):
        """Сохранение сгенерированной карты в текстовый файл (ASCII)."""
        print(f"Экспорт ASCII карты в {filename}...")
        with open(filename, "w", encoding="utf-8") as f:
            for y in range(self.height):
                row_chars = []
                for x in range(self.width):
                    t = self.grid[y][x]
                    if t == self.TILE_VOID:
                        row_chars.append("   ")
                    elif t == self.TILE_WALL:
                        row_chars.append("██")
                    elif t == self.TILE_ENTRANCE:
                        row_chars.append("IN")
                    elif t == self.TILE_EXIT:
                        row_chars.append("EX")
                    elif t == self.TILE_WATER:
                        row_chars.append("~~")
                    elif t == self.TILE_BRIDGE:
                        row_chars.append("==")
                    elif t == self.TILE_WINDOW:
                        row_chars.append("WW")
                    else:
                        row_chars.append("..")
                row = "".join(row_chars)
                f.write(row + "\n")

    def generate_tiles_json(self, filename="tiles_data.json", asset_path="assets/", is_isometric=True):
        """Создает массив тайлов, рассчитывает координаты/z-index и сохраняет в JSON."""
        print(f"Генерация массива тайлов и сохранение в {filename}...")
        cell_size = 100 
        iso_width = 100 
        iso_height = 50 
        
        tiles_data = []
        
        offset_x = 500
        offset_y = 500
        if is_isometric:
            offset_x = self.height * (iso_width / 2) + 500 

        for y in range(self.height):
            for x in range(self.width):
                tile = self.grid[y][x]
                if tile == self.TILE_VOID:
                    continue

                is_wall = tile in (self.TILE_WALL, self.TILE_WINDOW)
                base_dir = f"{asset_path}{self.loc_type}"
                
                if tile == self.TILE_WATER:
                    img_path = self._resolve_texture(
                        f"{asset_path}common/water.png",
                        [f"{base_dir}/water.png", f"{base_dir}/river.png"]
                    )
                    tile_h = iso_height if is_isometric else cell_size
                elif tile == self.TILE_BRIDGE:
                    img_path = self._resolve_texture(
                        f"{asset_path}common/bridge.png",
                        [f"{base_dir}/bridge.png", f"{base_dir}/floor.png"]
                    )
                    tile_h = iso_height if is_isometric else cell_size
                elif tile == self.TILE_ENTRANCE:
                    img_path = self._resolve_texture(
                        f"{base_dir}/entrance.png",
                        [f"{base_dir}/floor.png"]
                    )
                    tile_h = iso_height if is_isometric else cell_size
                elif tile == self.TILE_EXIT:
                    img_path = self._resolve_texture(
                        f"{base_dir}/exit.png",
                        [f"{base_dir}/floor.png"]
                    )
                    tile_h = iso_height if is_isometric else cell_size
                elif tile == self.TILE_WINDOW:
                    img_path = self._resolve_texture(
                        f"{base_dir}/wall/window.png",
                        [f"{base_dir}/window.png", f"{base_dir}/wall/1.png", f"{base_dir}/floor.png"]
                    )
                    tile_h = iso_width if is_isometric else cell_size
                elif is_wall:
                    variant = self._wall_variant(x, y)
                    wall_candidates = self._wall_texture_candidates(base_dir, variant)
                    img_path = self._resolve_texture(wall_candidates[0], wall_candidates[1:])
                    tile_h = iso_width if is_isometric else cell_size 
                else:
                    img_path = self._resolve_texture(
                        f"{base_dir}/floor.png",
                        [f"{base_dir}/ground.png"]
                    )
                    tile_h = iso_height if is_isometric else cell_size
                    
                if is_isometric:
                    tile_x = (x - y) * (iso_width / 2) + offset_x
                    tile_y = (x + y) * (iso_height / 2) + offset_y
                    z_index = -10000 if not is_wall else ((x + y) * 10 + 5)
                    final_y = tile_y - (tile_h - iso_height) if is_wall else tile_y
                else:
                    tile_x = x * cell_size + offset_x
                    tile_y = y * cell_size + offset_y
                    z_index = -10000 if not is_wall else 10
                    final_y = tile_y

                tiles_data.append({
                    "texture": {"src": img_path},
                    "width": iso_width if is_isometric else cell_size,
                    "height": tile_h,
                    "x": tile_x,
                    "y": final_y,
                    "sort": z_index,
                    "hidden": False,
                    "locked": True
                })

        with open(filename, "w", encoding="utf-8") as f:
            json.dump(tiles_data, f, indent=4)
        return tiles_data

    def export_png_from_json(self, json_filename="tiles_data.json", output_filename="map_render.png"):
        """Генерация PNG изображения путем наложения реальных тайлов из JSON файла."""
        if not PILLOW_INSTALLED:
            print("ВНИМАНИЕ: Библиотека Pillow не установлена. Пропуск генерации PNG.")
            return
            
        print(f"Сборка PNG ({output_filename}) на основе {json_filename}...")
        
        try:
            with open(json_filename, "r", encoding="utf-8") as f:
                tiles_data = json.load(f)
        except Exception as e:
            print(f"Ошибка чтения {json_filename}: {e}")
            return
            
        if not tiles_data:
            return

        # Находим границы, чтобы создать холст правильного размера
        min_x = min(t['x'] for t in tiles_data)
        min_y = min(t['y'] for t in tiles_data)
        max_x = max(t['x'] + t['width'] for t in tiles_data)
        max_y = max(t['y'] + t['height'] for t in tiles_data)
        
        img_w = int(max_x - min_x)
        img_h = int(max_y - min_y)
        
        # Создаем холст (черный фон, как в сцене Foundry)
        canvas = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 255))
        
        # Сортируем тайлы по Z-index (чтобы стены перекрывали пол и друг друга правильно)
        tiles_data.sort(key=lambda t: t['sort'])
        
        missing_assets = set()
        resample_filter = getattr(Image, 'Resampling', Image).LANCZOS # Совместимость версий Pillow
        
        for tile in tiles_data:
            img_path = tile['texture']['src']
            x = int(tile['x'] - min_x)
            y = int(tile['y'] - min_y)
            w = int(tile['width'])
            h = int(tile['height'])
            
            try:
                # Загружаем реальное изображение
                tile_img = Image.open(img_path).convert("RGBA")
                if tile_img.size != (w, h):
                    tile_img = tile_img.resize((w, h), resample_filter)
                
                # Накладываем с учетом прозрачности (альфа-канала)
                canvas.paste(tile_img, (x, y), tile_img)
            except FileNotFoundError:
                if img_path not in missing_assets:
                    print(f"  [!] Тайла нет на диске: {img_path} (пропущен при рендере PNG)")
                    missing_assets.add(img_path)
                    
        canvas.save(output_filename)
        print("PNG карта успешно склеена и сохранена!")

    def export_to_foundry_js(self, tiles_data, output_filename="foundry_scene.js", is_isometric=True):
        """Создает макрос FoundryVTT из уже сгенерированного массива тайлов."""
        cell_size = 100 
        iso_width = 100 
        iso_height = 50 
        
        # Размеры сцены
        if is_isometric:
            scene_w = (self.width + self.height) * iso_width + 1000
            scene_h = (self.width + self.height) * iso_height + 1000
        else:
            scene_w = self.width * cell_size + 1000
            scene_h = self.height * cell_size + 1000

        flags_js = ""
        if is_isometric:
            flags_js = """
        flags: {
            "grape_juice-isometrics": { is_isometric: true },
            "isometric": { "enabled": true, "perspective": "true_isometric" }
        }"""
        else:
            flags_js = "        flags: {}"

        macro_code = f"""
// === СГЕНЕРИРОВАННЫЙ МАКРОС FOUNDRY VTT ===
// Тип локации: {self.loc_type}
// Режим: {'Изометрия' if is_isometric else 'Базовое 2D'}
// Размер сетки: {self.width}x{self.height}

(async () => {{
    ui.notifications.info("Начинается генерация сцены...");

    const sceneData = {{
        name: "Procedural {self.loc_type.capitalize()} ({'ISO' if is_isometric else '2D'})",
        width: {scene_w},
        height: {scene_h},
        padding: 0.1,
        backgroundColor: "#000000",
        grid: {{
            type: 1, 
            size: {cell_size}
        }},{flags_js}
    }};

    const newScene = await Scene.create(sceneData);
    if (!newScene) return ui.notifications.error("Не удалось создать сцену.");

    const tilesData = {json.dumps(tiles_data, indent=4)};

    const BATCH_SIZE = 200;
    for (let i = 0; i < tilesData.length; i += BATCH_SIZE) {{
        const batch = tilesData.slice(i, i + BATCH_SIZE);
        await newScene.createEmbeddedDocuments("Tile", batch);
        console.log(`Создано тайлов: ${{Math.min(i + BATCH_SIZE, tilesData.length)}} из ${{tilesData.length}}`);
    }}

    await newScene.view();
    ui.notifications.info("Генерация локации успешно завершена!");
}})();
"""
        with open(output_filename, "w", encoding="utf-8") as f:
            f.write(macro_code.strip())
        print(f"Готово! Макрос сохранен в {output_filename}. Импортируйте его в FoundryVTT.")


def load_or_create_settings(filepath="settings.json"):
    """Загружает настройки. Если файла нет, создает стандартный."""
    default_settings = GeneratorSettings()
    
    if not os.path.exists(filepath):
        print(f"Файл {filepath} не найден. Создаю стандартный...")
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(default_settings.to_dict(), f, indent=4)
        return default_settings
        
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            settings = GeneratorSettings.from_dict(json.load(f))

            # Обновляем settings.json, если в нем отсутствуют ключи
            with open(filepath, "w", encoding="utf-8") as wf:
                json.dump(settings.to_dict(), wf, indent=4)
            return settings
    except Exception as e:
        print(f"Ошибка при чтении {filepath}: {e}. Используются настройки по умолчанию.")
        return default_settings


def load_or_create_asset_mapping(filepath="assets_mapping.json"):
    if not os.path.exists(filepath):
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_WALL_TEXTURE_MAP, f, indent=4, ensure_ascii=False)
        return DEFAULT_WALL_TEXTURE_MAP

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return DEFAULT_WALL_TEXTURE_MAP
        sanitized = {}
        for key, value in data.items():
            if isinstance(key, str) and isinstance(value, list):
                sanitized[key] = [str(v) for v in value if isinstance(v, str)]
        return sanitized or DEFAULT_WALL_TEXTURE_MAP
    except Exception:
        return DEFAULT_WALL_TEXTURE_MAP


if __name__ == "__main__":
    # Загружаем настройки из settings.json
    settings = load_or_create_settings("settings.json")
    wall_texture_map = load_or_create_asset_mapping(settings.asset_mapping_path)

    LOC_TYPE = settings.location_type
    WIDTH = settings.width
    HEIGHT = settings.height
    IS_ISO = settings.is_isometric
    ASSET_PATH = settings.asset_path
    RIVER_ENABLED = settings.river_enabled
    SEED = settings.seed

    if SEED is not None:
        random.seed(SEED)
    
    # Убеждаемся, что путь к ассетам заканчивается на слэш
    if not ASSET_PATH.endswith('/'):
        ASSET_PATH += '/'
    
    # 0. Создаем генератор и матрицу
    gen = ProceduralLevelGenerator(
        width=WIDTH,
        height=HEIGHT,
        loc_type=LOC_TYPE,
        wall_texture_map=wall_texture_map
    )
    gen.generate()
    gen.add_river_and_bridges(river_enabled=RIVER_ENABLED)

    # Папка для артефактов текущего запуска: out/<timestamp>/
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = os.path.join("out", timestamp)
    os.makedirs(output_dir, exist_ok=True)
    
    # 1. Экспорт ASCII-схемы
    gen.export_ascii_map(filename=os.path.join(output_dir, f"generated_{LOC_TYPE}_map.txt"))
    
    # 2. Экспорт массива в JSON
    json_filename = os.path.join(output_dir, f"generated_{LOC_TYPE}_tiles.json")
    tiles_data = gen.generate_tiles_json(
        filename=json_filename, 
        asset_path=ASSET_PATH, 
        is_isometric=IS_ISO
    )
    
    # 3. Сборка PNG-картинки из реальных тайлов (через JSON)
    gen.export_png_from_json(
        json_filename=json_filename,
        output_filename=os.path.join(output_dir, f"generated_{LOC_TYPE}_map.png")
    )
    
    # 4. Экспорт макроса для Foundry
    macro_name = os.path.join(output_dir, f"foundry_{LOC_TYPE}_{'iso' if IS_ISO else '2d'}_macro.js")
    gen.export_to_foundry_js(
        tiles_data=tiles_data,
        output_filename=macro_name, 
        is_isometric=IS_ISO
    )