import random
import json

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
        """
        Генерация подземелья в стиле Diablo 1 (Комнаты и коридоры).
        Упрощенный алгоритм случайного размещения комнат и соединения их L-образными коридорами.
        """
        rooms = []
        num_rooms = random.randint(10, 20)
        
        for _ in range(num_rooms):
            rw = random.randint(4, 8)
            rh = random.randint(4, 8)
            rx = random.randint(1, self.width - rw - 1)
            ry = random.randint(1, self.height - rh - 1)
            
            # Проверка на пересечение
            overlap = False
            for r in rooms:
                if (rx < r['x'] + r['w'] + 1 and rx + rw + 1 > r['x'] and
                    ry < r['y'] + r['h'] + 1 and ry + rh + 1 > r['y']):
                    overlap = True
                    break
            
            if not overlap:
                rooms.append({'x': rx, 'y': ry, 'w': rw, 'h': rh})
                # "Выкапываем" комнату
                for y in range(ry, ry + rh):
                    for x in range(rx, rx + rw):
                        self.grid[y][x] = 0
                        
        # Соединяем комнаты коридорами
        for i in range(1, len(rooms)):
            r1 = rooms[i - 1]
            r2 = rooms[i]
            c1_x, c1_y = r1['x'] + r1['w'] // 2, r1['y'] + r1['h'] // 2
            c2_x, c2_y = r2['x'] + r2['w'] // 2, r2['y'] + r2['h'] // 2
            
            # L-образный коридор
            if random.choice([True, False]):
                self._dig_corridor(c1_x, c2_x, c1_y, True)  # По горизонтали
                self._dig_corridor(c1_y, c2_y, c2_x, False) # По вертикали
            else:
                self._dig_corridor(c1_y, c2_y, c1_x, False) # По вертикали
                self._dig_corridor(c1_x, c2_x, c2_y, True)  # По горизонтали

    def _dig_corridor(self, start, end, static_coord, is_horizontal):
        """Вспомогательная функция для прокладки коридоров."""
        step = 1 if start < end else -1
        for i in range(start, end + step, step):
            if is_horizontal:
                self.grid[static_coord][i] = 0
                self.grid[static_coord+1][i] = 0 # Широкий коридор
            else:
                self.grid[i][static_coord] = 0
                self.grid[i][static_coord+1] = 0

    def _generate_cave(self):
        """
        Генерация пещер клеточными автоматами (как в Diablo 1 Caves).
        """
        # Инициализация шумом (45% стен)
        for y in range(self.height):
            for x in range(self.width):
                if x == 0 or y == 0 or x == self.width - 1 or y == self.height - 1:
                    self.grid[y][x] = 1 # Границы всегда стены
                else:
                    self.grid[y][x] = 1 if random.random() < 0.45 else 0
                    
        # 4 итерации сглаживания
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

        # Обеспечение связности (Diablo 1 Cave generation step)
        self._ensure_connectivity()

    def _ensure_connectivity(self):
        """
        Находит все открытые зоны (комнаты/пещеры) и заливает стенами все, кроме самой большой.
        Это гарантирует, что подземелье будет 100% проходимым без изолированных комнат.
        """
        visited = [[False for _ in range(self.width)] for _ in range(self.height)]
        regions = []

        for y in range(self.height):
            for x in range(self.width):
                if self.grid[y][x] == 0 and not visited[y][x]:
                    # BFS (Поиск в ширину) для нахождения всего региона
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

        # Оставляем только самый большой регион, остальные "закапываем"
        if regions:
            regions.sort(key=len, reverse=True)
            for region in regions[1:]:
                for rx, ry in region:
                    self.grid[ry][rx] = 1

    def _get_wall_bitmask(self, x, y):
        """
        Вычисляет битовую маску для стены на основе 4-х соседей (С, В, Ю, З).
        Используется в Diablo 1 для выбора правильного мегатайла (Megatile).
        """
        mask = 0
        # Север (Верхний-правый край в изометрии)
        if y > 0 and self.grid[y - 1][x] == 1: mask += 1
        # Восток (Нижний-правый край в изометрии)
        if x < self.width - 1 and self.grid[y][x + 1] == 1: mask += 2
        # Юг (Нижний-левый край в изометрии)
        if y < self.height - 1 and self.grid[y + 1][x] == 1: mask += 4
        # Запад (Верхний-левый край в изометрии)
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
                # Создаем естественные "сгустки" (деревья растут группами)
                elif x > 0 and self.grid[y][x-1] == 1 and random.random() < 0.5:
                    self.grid[y][x] = 1

    def export_to_foundry_js(self, output_filename="foundry_scene.js", asset_path="worlds/myworld/images/tiles/"):
        """
        Конвертирует сетку в массив тайлов и оборачивает в JS макрос для FoundryVTT.
        Учитывает изометрическую проекцию.
        """
        # Базовые параметры
        cell_size = 100 # Размер ячейки сцены в Foundry
        iso_width = 100 # Ширина изометрического тайла (ромб)
        iso_height = 50 # Высота изометрического тайла (ромб)
        
        tiles_data = []
        
        # Смещение, чтобы координаты не уходили в минус (так как X = x - y)
        offset_x = self.height * (iso_width / 2) + 500 
        offset_y = 500

        for y in range(self.height):
            for x in range(self.width):
                is_wall = self.grid[y][x] == 1
                
                # Выбираем изображение на основе типа локации
                if is_wall:
                    # В оригинальном Diablo тайлы выбирались на основе битовой маски соседей
                    bitmask = self._get_wall_bitmask(x, y)
                    img_path = f"{asset_path}{self.loc_type}_wall_{bitmask}.png"
                    # Стенам задаем большую высоту отображения, если это предусмотрено ассетом (например 100x150)
                    tile_h = iso_width  # Зависит от вашего ассета стены, обычно они выше пола
                else:
                    img_path = f"{asset_path}{self.loc_type}_floor.png"
                    tile_h = iso_height # Пол плоский
                    
                # Математика изометрической проекции:
                # Классический Cartesian -> Isometric
                iso_x = (x - y) * (iso_width / 2) + offset_x
                iso_y = (x + y) * (iso_height / 2) + offset_y
                
                # Сортировка по Z для правильного перекрытия спрайтов в изометрии (Painter's Algorithm)
                # Чем ниже тайл на экране (больше iso_y), тем выше он должен быть в слоях
                z_index = (x + y) * 10
                if is_wall: z_index += 5 # Стены всегда поверх пола в той же клетке
                
                tiles_data.append({
                    "texture": {"src": img_path},
                    "width": iso_width,
                    "height": tile_h,
                    "x": iso_x,
                    # Если текстура стены высокая, ее нужно сдвинуть вверх, чтобы основание совпало с клеткой.
                    # Предполагаем, что точка привязки стены - нижний центр. В Foundry тайлы строятся от левого верхнего угла.
                    "y": iso_y - (tile_h - iso_height) if is_wall else iso_y,
                    "sort": z_index,
                    "hidden": False,
                    "locked": True
                })

        # Генерируем код JS Макроса
        macro_code = f"""
// === СГЕНЕРИРОВАННЫЙ МАКРОС FOUNDRY VTT ===
// Тип локации: {self.loc_type}
// Размер сетки: {self.width}x{self.height}

(async () => {{
    ui.notifications.info("Начинается генерация сцены...");

    // 1. Создаем сцену с включенной изометрией
    const sceneData = {{
        name: "Procedural {self.loc_type.capitalize()}",
        width: {(self.width + self.height) * iso_width + 1000},
        height: {(self.width + self.height) * iso_height + 1000},
        padding: 0.1,
        backgroundColor: "#000000",
        grid: {{
            type: 1, // Квадратная сетка (базовая для Foundry)
            size: {cell_size}
        }},
        flags: {{
            // Флаги для популярных модулей изометрии (например, Grape_Juice или Isometric)
            "grape_juice-isometrics": {{
                is_isometric: true
            }},
            "isometric": {{
                "enabled": true,
                "perspective": "true_isometric"
            }}
        }}
    }};

    const newScene = await Scene.create(sceneData);
    if (!newScene) return ui.notifications.error("Не удалось создать сцену.");

    // 2. Данные тайлов
    const tilesData = {json.dumps(tiles_data, indent=4)};

    // 3. Создаем тайлы батчами (чтобы не перегрузить базу данных Foundry)
    const BATCH_SIZE = 200;
    for (let i = 0; i < tilesData.length; i += BATCH_SIZE) {{
        const batch = tilesData.slice(i, i + BATCH_SIZE);
        await newScene.createEmbeddedDocuments("Tile", batch);
        console.log(`Создано тайлов: ${{Math.min(i + BATCH_SIZE, tilesData.length)}} из ${{tilesData.length}}`);
    }}

    // Переходим на созданную сцену
    await newScene.view();
    ui.notifications.info("Генерация локации успешно завершена!");
}})();
"""
        with open(output_filename, "w", encoding="utf-8") as f:
            f.write(macro_code.strip())
        print(f"Готово! Макрос сохранен в {output_filename}. Импортируйте его в FoundryVTT.")


if __name__ == "__main__":
    # Настройки генерации
    # loc_type может быть: 'dungeon' (подземелье), 'cave' (пещера), 'forest' (лес), 'meadow' (луг)
    LOCATION_TYPE = "dungeon" 
    
    # Путь к папке в Foundry, где лежат ваши тайлы
    # ПРИМЕР: "worlds/my_world/images/isometric/"
    FOUNDRY_ASSET_PATH = "images/procedural/"
    
    # Создаем генератор
    gen = ProceduralLevelGenerator(width=30, height=30, loc_type=LOCATION_TYPE)
    
    # Генерируем массив уровня
    gen.generate()
    
    # Экспортируем в JS для Foundry
    gen.export_to_foundry_js(output_filename=f"foundry_{LOCATION_TYPE}_macro.js", asset_path=FOUNDRY_ASSET_PATH)