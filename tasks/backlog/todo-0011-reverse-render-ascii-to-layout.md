# Суть проблемы

> **Статус: реализовано** (ветка `feature/reverse`, 5 коммитов, 2026-11-12)
> Python+JS парсер, API endpoint, UI (web+static), parity + e2e тесты.

boxframe умеет прямой рендер `blocks → ASCII` и экспорт/импорт в JSON.
Обратного преобразования **ASCII → blocks** нет: пользователь (или ИИ-агент)
может получить псевдографикy из внешнего источника (скопировать из чата,
получить из LLM, загрузить `.txt`) и захотеть редактировать её в редакторе.
Сейчас единственный путь — вручную воссоздавать макет блок за блоком.

Обратный рендер (в паре с экспортом ASCII) замыкает цикл:
```
blocks ──render──→ ASCII ──parse──→ blocks
```

# Задача

Реализовать **парсер псевдографики** (`ASCII → список блоков`), восстанавливающий
макет с корректной иерархией, геометрией, стилями рамок и распознаванием типов
по визуальным сигнатурам. Парсер принимает raw ASCII-строку (как возвращает
`PseudoGraphicRenderer.render()`) и выдаёт плоский список блоков в формате,
совместимом с существующим импортом (`parseLayoutJson` → `replaceState`).

# Принятый подход — иерархическая декомпозиция (Вариант 3)

## Общее описание

Парсер работает **сверху вниз**:

```
ASCII string
  │
  ▼
[1] Grid parse → 2D-массив символов (rows × cols)
  │
  ▼
[2] Outline detection → все замкнутые прямоугольники (corners + sides)
  │
  ▼
[3] Hierarchy nesting → вложенные прямоугольники как children
  │
  ▼
[4] Attached detection → header/footer/sidebar по сигнатурам внутри box
  │
  ▼
[5] Type classification → grid, button, divider, hline, vline, text
  │
  ▼
[6] Content extraction → текст из внутренней области
  │
  ▼
[7] Border style inference → solid/dashed/dotted/double по символам
  │
  ▼
Flat block list (block_type, x, y, width, height, content, border_style,
                  parent_id, order, meta)
```

## Шаг 1 — Grid parse

Входная строка разбивается на строки (`\n`). Каждая строка — массив символов.
Разная длина строк дополняется пробелами до максимальной. Результат:
`grid[row][col] = char`, размеры `H × W`.

## Шаг 2 — Outline detection (прямоугольники)

### Алгоритм

1. **Сбор corner-кандидатов.** Все символы из `TL_CHARS ∪ TR_CHARS ∪ BL_CHARS ∪ BR_CHARS`
   (см. ниже) — потенциальные углы.

2. **Сопоставление углов.** Для каждой пары `(TL, TR)` на одной строке:
   проверить, что между ними непрерывная горизонтальная линия (один из `H_CHARS`).
   Для каждой пары `(TL, BL)` в одном столбце: непрерывная вертикальная линия
   (один из `V_CHARS`). Замкнуть в прямоугольник: `(TL, TR, BL, BR)` где все
   четыре стороны непрерывны.

3. **Стиль рамки.** Из преобладающего символа стороны (`─` → solid, `┄` → dashed,
   `┈` → dotted, `═` → double).

### Character sets

```python
TL_CHARS = {"┌", "╔"}
TR_CHARS = {"┐", "╗"}
BL_CHARS = {"└", "╚"}
BR_CHARS = {"┘", "╝"}
H_CHARS  = {"─", "┄", "┈", "═"}
V_CHARS  = {"│", "┆", "┊", "║"}
JUNCTION_CHARS = {"├", "┤", "┬", "┴", "┼",
                  "╠", "╣", "╦", "╩", "╬",
                  "╤", "╥", "╧", "╨",
                  "╞", "╟", "╡", "╢"}
```

Все `TL_CHARS + H_CHARS + TR_CHARS + ...` — из `BORDERS` dict рендерера.
Corner-символы **не различают стиль** (dashed/dotted используют те же углы, что
solid) — стиль определяется только по символам сторон.

## Шаг 3 — Hierarchy nesting

Прямоугольник A **вложен** в B, если:
```
A.x >= B.x + 1  AND  A.y >= B.y + 1  AND
A.x + A.width <= B.x + B.width - 1  AND
A.y + A.height <= B.y + B.height - 1
```

Строится дерево. Корневые прямоугольники (`parent = None`) получают
`parent_id = null`. Вложенные — `parent_id = <id родителя>`.

**Координаты детей** — относительные (как в БД: `x`/`y` относительно внутренней
области родителя, т.е. `child.x = abs_child.x - parent.x - 1`).

## Шаг 4 — Attached detection

Для каждого прямоугольника-ребёнка, у которого родитель определён на шаге 3,
проверить условия прилипания (точно как в рендерере):

| Тип | Условие (внутренняя область `bw-2 × bh-2`) | Сигнатура в ASCII |
|-----|----------------------------------------------|-------------------|
| `header` | `child.y < 0` (верхняя сторона отсечена рамкой box) | Горизонтальная линия на всю внутреннюю ширину + junctions `├`/`┤` на рамке box в строке `py + child_height` |
| `footer` | `child.y + child.height > inner_h` (нижняя отсечена) | Горизонтальная линия + junctions `├`/`┤` в строке `py + 1 + inner_h - ch` |
| `sidebar` (left) | `child.x < 0` (левая отсечена) | Вертикальная линия + junctions `┬`/`┴` на рамке |
| `sidebar` (right) | `child.x + child.width > inner_w` (правая отсечена) | Вертикальная линия + junctions `┬`/`┴` |

**Ключевая сигнатура** attached-блока: у него **нет** полной рамки (corners
только с одной стороны или вообще отсутствуют). Вместо этого — **одна линия**
(горизонтальная/вертикальная) на всю внутреннюю протяженность родителя, с
junction-символами на рамке родителя.

**Параметры для вывода:** `x = 0` (header/footer/sidebar left) или
`x = inner_w - w` (sidebar right); `y = 0` (header/sidebar) /
`y = inner_h - h` (footer). Это **эффективные** координаты — но для
импорта они сохраняются как нормальные, т.к. без информации об «отклейке»
мы не можем восстановить сохранённые `y'` (negative для header).
**Допущение:** сохранённый `y = -1` для header (минимальный прилипатель),
`y = inner_h - h + 1` для footer; `x = -1` / `x = inner_w - w + 1` для sidebar.

## Шаг 5 — Type classification

Для каждого обнаруженного прямоугольника (не attached):

| Сигнатура | Тип |
|-----------|-----|
| Прямоугольник + junctions `┼├┤┬┴` внутри (перегородки) | `grid` |
| `h == 1`, обрамлён `[` `]` (квадратные скобки, не box-drawing) | `button` |
| `h == 2`, верхняя сторона `│`, нижняя `└─┘` (без верхних corners) | `button` (h=2) |
| `w > 1`, `h == 1`, только `─┄┈═` без corners | `hline` |
| `w == 1`, `h > 1`, только `│┆┊║` без corners | `vline` |
| `h >= 1`, горизонтальная линия + текст поверх (сегменты) | `divider` |
| Без рамки (не обнаружен как прямоугольник), текст | `text` |
| Прямоугольник, без перегородок | `box` (default для контейнеров) |
| Прямоугольник, у которого `content` совпадает с lorem-placeholder | `content` |

### Grid: извлечение `cols`/`rows`

Из junction-символов `┼├┤┬┴` внутри прямоугольника выводим число перегородок
→ `cols = v_partitions + 1`, `rows = h_partitions + 1`. Записываем в
`meta = {"cols": N, "rows": M}`. Кастомные `col_widths`/`row_heights`
выводим из префиксных сумм позиций перегородок.

### Divider: сигнатура

Горизонтальная линия (row с `─`/`┄`/`┈`/`═`) **без** углов (не часть
прямоугольника), на которой есть **непробельные текстовые сегменты**
(символы не из `H_CHARS`) — это `divider` с подписью. Если линия одна и
текста нет → `hline`.

### Button: сигнатура

Одна строка, начинающаяся с `[` и заканчивающаяся `]`, содержимое между ними —
`button h=1`. Для `h=2`: строка `│text│` + строка `└───┘` без верхних углов.

## Шаг 6 — Content extraction

Для каждого прямоугольника внутренняя область (`x+1..x+w-2`, `y+1..y+h-2`)
извлекается как текст (строки, join `\n`). Leading/trailing пробелы каждой
строки сохраняются (они значимы для позиционирования).

Для `text`-блоков (без рамки): извлекаются группы смежных непробельных строк,
не покрытых прямоугольниками.

## Шаг 7 — Border style inference

Из обнаруженных на шаге 2 символов стороны:
```python
STYLE_BY_CHAR = {"─": "solid", "┄": "dashed", "┈": "dotted", "═": "double"}
```
Преобладающий символ всех сторон → `border_style`. Разные стороны одного
прямоугольника → берётся стиль большей стороны (fallback: solid).

## Допущения и неоднозначности

| Что теряется | Как разрешаем |
|--------------|---------------|
| `box` vs `content` (визуально идентичны) | По умолчанию `box`; если content ≈ lorem → `content` |
| z-order (перекрывающиеся блоки) | Порядок определяется иерархией: ребёнок всегда поверх родителя;siblings — по `order = index` (порядок обнаружения) |
| `parent_id` для не-container блоков | Вложенность по геометрии (прямоугольник внутри прямоугольника) |
| `meta.text_align` / `meta.vertical_align` | Не восстанавливаем (дефолт). Позже: эвристика по позиции текста внутри области |
| `meta.fill` | Fill-символ ≠ пробел и ≠ рамка → `meta.fill = char` (частично) |
| Сохранённые vs эффективные координаты attached | Допущение: минимальный negative offset (`-1`) |
| `grid` без structure vs `box` | Junctions внутри → `grid`; без → `box` |
| `button` vs текст в скобках | Только одиночная строка `[...]` → button; в рамке → box с content |

## Входной формат

Парсер принимает **raw ASCII** — ровно то, что возвращает
`PseudoGraphicRenderer.render()` (`"\n".join(lines)` с rstrip строк).

**Не принимает:** HTML-оверлей, JSON export, Markdown. Только псевдографика.

## Интеграция с редактором

### Web (API)

Новый endpoint:
```
POST /api/layouts/{id}/import-ascii
Content-Type: application/json
Body: { "ascii": "...", "mode": "replace" | "add" }
```
- Парсит ASCII, создаёт блоки (как `import_project` — свежие id, без
  autosize/normalization).
- `mode: "replace"` — полная замена блоков layout.
- `mode: "add"` — добавляет поверх существующих.

### Static (editor)

Кнопка **«Import ASCII»** в dropdown рядом с существующим Import (JSON).
Input: `textarea` (paste) или `input[type=file]` (`.txt`).

JS-парсер (`core/ascii_parser.js`) работает по тому же алгоритму → отдаёт
плоский список блоков → `prepareImport` → `replaceState`.

### Shared

Алгоритм дублируется Python (`services/ascii_parser.py`) и JS
(`static/js/core/ascii_parser.js`), как рендерер (parity-тесты).

## API выходной формат (Python)

```python
def parse_ascii(text: str) -> tuple[int, int, list[dict]]:
    """Parse pseudographic ASCII into (width, height, blocks).

    Returns blocks as flat dicts compatible with the editor's flat format:
    { id, block_type, x, y, width, height, content, border_style,
      meta, parent_id, order }
    """
```

## Структура файлов (новая)

```
boxframe/
├── services/
│   └── ascii_parser.py         # Python-парсер (основной)
├── static/js/core/
│   └── ascii_parser.js         # JS-порт (parity)
tests/
├── test_ascii_parser.py        # Python unit-тесты
├── js/test_ascii_parser.js     # JS unit-тесты
└── test_ascii_parser_parity.py # Parity Python↔JS
```

## Тесты

### Round-trip (основная стратегия)

```python
@pytest.mark.parametrize("blocks", [...various block sets...])
def test_roundtrip(blocks):
    ascii_art = renderer.render_simple(blocks)
    _, _, parsed_blocks = parse_ascii(ascii_art)
    re_rendered = renderer.render_simple(parsed_blocks)
    assert ascii_art == re_rendered
```

**Не** точное сравнение блоков (парсер не восстанавливает z-order, align,
parent_type — проверяем идентичность **вывода** после ре-рендера).

### Edge cases

- Пустой input → пустой blocks list
- Текст без рамок → только `text`-блоки
- Вложенные box в box в box → корректная иерархия
- Grid с junctions → `cols`/`rows` из meta
- Attached header/footer/sidebar → типы распознаны
- hline, vline, divider (с подписью и без) → типы
- button (h=1, h=2) → тип и content
- Все 4 border_style → корректный `border_style`
- Наложение блоков (без перекрытия рамок) → оба распознаны
- Некорректный ASCII (обрывочные линии) → graceful degradation (частичные
  результаты или пустой список)

## Ограничения (v1)

- **Не** восстанавливается z-order перекрывающихся одноуровневых siblings.
- **Не** восстанавливаются `meta.text_align`, `meta.vertical_align`, стрелки
  (`meta.arrow_start`/`arrow_end`).
- **Не** поддерживается input с HTML-оверлеем (только чистый ASCII).
- **Не** обрабатываются артефакты fill-символов как separate-блоки (fill
  внутри box — часть content area).
- Сложные случаи: перекрывающиеся рамки (общие стороны), T-junction от
  прилипания sidebar × header в углу — на v1 распознаются как обычный box
  с junction-символами на стороне (partial result).

## Реализация (порядок)

1. `ascii_parser.py` — каркас (steps 1–2), тесты на прямоугольники.
2. Steps 3–4 — иерархия + attached, тесты на вложенность.
3. Step 5 — type classification (grid, button, hline, vline, divider).
4. Steps 6–7 — content + style, round-trip тесты.
5. JS-порт + parity-тесты.
6. API endpoint + UI (Import ASCII button).
7. e2e-тест: paste ASCII → editor → render → identical output.
