import random
import json
import os
from datetime import datetime

# Пытаемся импортировать библиотеку для генерации изображений
try:
    from PIL import Image, ImageDraw
    PILLOW_INSTALLED = True
except ImportError:
    PILLOW_INSTALLED = False

class ProceduralLevelGenerator:
    def __init__(self, width=40, height=40, loc_type="dungeon"):
        """
        Инициализация генератора.
        :param width: Ширина сетки (в тайлах)
        :param height: Высота сетки (в тайлах)
        :param loc_type: Тип локации ('dungeon', 'cave', 'forest', 'meadow')
        """
        self.width = width
        self.height = height
        self.loc_type = loc_type.lower()
        # 0 = пол/земля, 1 = стена/препятствие/дерево
        self.grid = [[1 for _ in range(width)] for _ in range(height)]
        
    def generate(self):
        if self.loc_type == "dungeon":
            self._generate_dungeon()
        elif self.loc_type == "cave":
            self._generate_cave()
        elif self.loc_type == "forest":
            self._generate_outdoors(density=0.35) # Больше деревьев
        elif self.loc_type == "meadow":
            self._generate_outdoors(density=0.05) # Почти пусто
        else:
            print(f"Неизвестный тип локации: {self.loc_type}. Используется dungeon.")
            self._generate_dungeon()
            
    def _generate_dungeon(self):
        """Генерация подземелья (Комнаты и коридоры)."""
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

    def _dig_corridor(self, start, end, static_coord, is_horizontal):
        step = 1 if start < end else -1
        for i in range(start, end + step, step):
            if is_horizontal:
                self.grid[static_coord][i] = 0
                self.grid[static_coord+1][i] = 0
            else:
                self.grid[i][static_coord] = 0
                self.grid[i][static_coord+1] = 0

    def _generate_cave(self):
        """Генерация пещер клеточными автоматами."""
        for y in range(self.height):
            for x in range(self.width):
                if x == 0 or y == 0 or x == self.width - 1 or y == self.height - 1:
                    self.grid[y][x] = 1 
                else:
                    self.grid[y][x] = 1 if random.random() < 0.45 else 0
                    
        for _ in range(4):
            new_grid = [[1 for _ in range(self.width)] for _ in range(self.height)]
            for y in range(1, self.height - 1):
                for x in range(1, self.width - 1):
                    walls = self._count_alive_neighbors(x, y)
                    if walls >= 5:
                        new_grid[y][x] = 1
                    elif walls <= 2:
                        new_grid[y][x] = 0
                    else:
                        new_grid[y][x] = self.grid[y][x]
            self.grid = new_grid

        self._ensure_connectivity()

    def _ensure_connectivity(self):
        """Гарантирует связность пещеры."""
        visited = [[False for _ in range(self.width)] for _ in range(self.height)]
        regions = []

        for y in range(self.height):
            for x in range(self.width):
                if self.grid[y][x] == 0 and not visited[y][x]:
                    region = []
                    queue = [(x, y)]
                    visited[y][x] = True
                    while queue:
                        cx, cy = queue.pop(0)
                        region.append((cx, cy))
                        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                            nx, ny = cx + dx, cy + dy
                            if 0 <= nx < self.width and 0 <= ny < self.height:
                                if self.grid[ny][nx] == 0 and not visited[ny][nx]:
                                    visited[ny][nx] = True
                                    queue.append((nx, ny))
                    regions.append(region)

        if regions:
            regions.sort(key=len, reverse=True)
            for region in regions[1:]:
                for rx, ry in region:
                    self.grid[ry][rx] = 1

    def _get_wall_bitmask(self, x, y):
        """Вычисляет битовую маску для стены (соседи: С, В, Ю, З)."""
        mask = 0
        if y > 0 and self.grid[y - 1][x] == 1: mask += 1
        if x < self.width - 1 and self.grid[y][x + 1] == 1: mask += 2
        if y < self.height - 1 and self.grid[y + 1][x] == 1: mask += 4
        if x > 0 and self.grid[y][x - 1] == 1: mask += 8
        return mask

    def _count_alive_neighbors(self, x, y):
        count = 0
        for i in [-1, 0, 1]:
            for j in [-1, 0, 1]:
                if i == 0 and j == 0:
                    continue
                if self.grid[y + j][x + i] == 1:
                    count += 1
        return count

    def _generate_outdoors(self, density):
        """Генерация открытых пространств (луг, лес)."""
        self.grid = [[0 for _ in range(self.width)] for _ in range(self.height)]
        for y in range(self.height):
            for x in range(self.width):
                if random.random() < density:
                    self.grid[y][x] = 1
                elif x > 0 and self.grid[y][x-1] == 1 and random.random() < 0.5:
                    self.grid[y][x] = 1

    def export_ascii_map(self, filename="map_ascii.txt"):
        """Сохранение сгенерированной карты в текстовый файл (ASCII)."""
        print(f"Экспорт ASCII карты в {filename}...")
        with open(filename, "w", encoding="utf-8") as f:
            for y in range(self.height):
                row = "".join(["██" if self.grid[y][x] == 1 else ".. " for x in range(self.width)])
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
                is_wall = self.grid[y][x] == 1
                base_dir = f"{asset_path}{self.loc_type}"
                
                if is_wall:
                    bitmask = self._get_wall_bitmask(x, y)
                    img_path = f"{base_dir}/wall/{bitmask}.png"
                    tile_h = iso_width if is_isometric else cell_size 
                else:
                    img_path = f"{base_dir}/floor.png"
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
    default_settings = {
        "width": 30,
        "height": 30,
        "location_type": "forest",
        "is_isometric": False,
        "asset_path": "assets/"
    }
    
    if not os.path.exists(filepath):
        print(f"Файл {filepath} не найден. Создаю стандартный...")
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(default_settings, f, indent=4)
        return default_settings
        
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            settings = json.load(f)
            # Дополняем отсутствующие ключи стандартными
            for key, val in default_settings.items():
                if key not in settings:
                    settings[key] = val
            return settings
    except Exception as e:
        print(f"Ошибка при чтении {filepath}: {e}. Используются настройки по умолчанию.")
        return default_settings


if __name__ == "__main__":
    # Загружаем настройки из settings.json
    settings = load_or_create_settings("settings.json")
    
    LOC_TYPE = settings.get("location_type", "forest")
    WIDTH = settings.get("width", 30)
    HEIGHT = settings.get("height", 30)
    IS_ISO = settings.get("is_isometric", False)
    ASSET_PATH = settings.get("asset_path", "assets/")
    
    # Убеждаемся, что путь к ассетам заканчивается на слэш
    if not ASSET_PATH.endswith('/'):
        ASSET_PATH += '/'
    
    # 0. Создаем генератор и матрицу
    gen = ProceduralLevelGenerator(width=WIDTH, height=HEIGHT, loc_type=LOC_TYPE)
    gen.generate()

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