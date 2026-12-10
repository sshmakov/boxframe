# Суть проблемы

boxframe умеет рендер `blocks → ASCII`, но обратного преобразования нет.
Пользователь или ИИ-агент, получивший псевдографику из внешнего источника
(чат, LLM, .txt-файл), не может загрузить её в редактор — единственный путь
воссоздавать макет вручную, блок за блоком.

# Задача

Реализовать парсер `ASCII → blocks` (иерархическая декомпозиция, Вариант 3
из спецификации todo-0011), включая:
- Python и JS реализации (parity)
- API endpoint
- UI-интеграцию (web + static редактор)
- Полное покрытие тестами

# План работ

- [x] Базовый парсинг сетки + детекция прямоугольников + базовые box
- [x] Вложенность (parent-child)
- [x] Attached-элементы (header/footer/sidebar) + grid + junctions
- [x] Классификация типов (button, text, divider, hline, vline) + извлечение контента
- [x] JS-порт + parity-тесты
- [x] API endpoint + UI-кнопка (web + static)
- [x] E2E-тест: paste ASCII → editor → verify blocks

# Исследование

## Подходы к обратному рендеру

Рассмотрены 4 варианта:
1. **Плоский regex-поиск** — быстро, но не различает вложенность и attached
2. **Контекстная grammar** — точная, но требует определения формальной грамматики псевдографики
3. **Иерархическая декомпозиция** (выбран) — сканирование углов → verification сторон → вложенность → attached-junctions → типизация → контент → стили
4. **ML/эвристики** — перебор, неопределимость без формальных правил

Вариант 3 выбран как баланс: использует известную структуру бокс-драуинга
(углы → стороны → замыкание), не требует тренировки данных, детерминирован.

## Ключевые находки

- **Attached-элементы не образуют замкнутых прямоугольников** — детектируются
  через junction-символы (├/┤, ┬/┴) на рамке родителя + непрерывная линия между ними
- **Button h=1** использует литеральные `[` `]` (не box-drawing) — отдельная сигнатура
- **Grid vs attached** — grid-перегородки имеют ┼/╬ внутри или множественные
  junction-ы на одной стороне; attached — единственный full-span ├/┤
- **z-order потерян** в ASCII → sidebar round-trip имеет фундаментальное
  ограничение (box hint просвечивает через sidebar)
- **Button centering heuristic**: lead≈trail пробелы → button; начало с `[` →
  type-hint (не button)

# Выполнение задачи

## Реализовано (6 коммитов на `feature/reverse`)

| Шаг | Результат | Файлы |
|-----|-----------|-------|
| Спека | todo-0011 (315 строк) | `tasks/backlog/todo-0011-reverse-render-ascii-to-layout.md` |
| Python-парсер | 7 шагов алгоритма, ~850 строк | `boxframe/services/ascii_parser.py` |
| API | `POST /api/layouts/{id}/import-ascii` (replace/add) | `boxframe/api/layouts.py` |
| UI web | Кнопка + модалка | `boxframe/templates/pages/editor.html` |
| JS-парсер | Полный порт Python (IIFE) | `boxframe/static/js/core/ascii_parser.js` |
| UI static | Кнопка + модалка, локальный `parseAscii()` | `boxframe/static/editor/index.html`, `editor.js` |

## Тесты (83 новых)

| Набор | Количество | Что покрывает |
|-------|-----------|---------------|
| `tests/test_ascii_parser.py` | 35 | Grid, rect detection, round-trip, lines, grid, button, text, divider, attached |
| `tests/api/test_layouts.py` (+5) | 5 | Endpoint: replace, add, empty→400, 404, nested |
| `tests/test_ascii_parser_parity.py` | 16 | Python↔JS идентичность (16 кейсов) |
| `tests/js/test_ascii_parser.js` | 24 | Зеркало Python-тестов в JS |
| `tests/e2e/test_editor.py` (+3) | 3 | Web replace, web add, static local parse |

## Что не получилось

- **Sidebar round-trip не идентичен** — z-order потерян при рендере:
  `box`-hint `[box]` просвечивает через область sidebar. Фундаментальное
  ограничение ASCII (не ошибка парсера). Тест ослаблен на структурную
  проверку (присутствие ┬/┴).
- **`_create_project_with_block` + Alpine x-model** — Playwright `.check()`
  на radio внутри Alpine-модалки не обновляет `x-model` без `page.evaluate`.
  Решено прямым `el._x_dataStack[0].asciiMode = 'add'`.

# Замечания

1. **`store.layoutId` не существует** — свойство живёт в Alpine-state
   (`this.layoutId`), не на store-объекте. При интеграции методов,
   различающих web/static режим, всегда использовать `this.layoutId`.

2. **renderer.js `walk` рекурсия при `id === undefined`** — если блок передан
   в `render()` без `id`, `c.parent_id === b.id` (`undefined === undefined`)
   даёт ложное совпадение и бесконечную рекурсию. Все тестовые блоки обязаны
   иметь явный `id`.

3. **Attached header/footer height off-by-one** — `height = content_rows + 1`
   (строка junction-линии не входит в контент, но входит в effective-height).

4. **Парити-тесты — параметризованные** — легко расширять кейсами. При
   изменении парсера на любой стороне (py/js) — гонять parity первыми.

5. **Button centering heuristic** — потенциально ложноположительна для box
   с коротким центрированным контентом. Текущий guard (skip если контент
   начинается с `[`) достаточен, но стоит помнить при расширении типов.

6. **Формат `_render_blocks` helper в Python-тестах** — должен строить
   parent→children дерево (не плоский список), т.к. renderer ожидает
   вложенную структуру `RenderBlock.children`.
