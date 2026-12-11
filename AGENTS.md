# AGENTS.md — boxframe

## О проекте

**boxframe** — редактор UI-макетов в псевдографике (ASCII/Unicode box-drawing). Макеты машиночитаемы, самодокументируемы и оптимизированы для потребления ИИ-агентами.

**Стек:** Python 3.11+, FastAPI, SQLAlchemy (aiosqlite), Jinja2, HTMX 2, Alpine.js 3.

**Глоссарий терминов:** [GLOSSARY.md](GLOSSARY.md)

## Структура

```
boxframe/
├── boxframe/
│   ├── api/                    # FastAPI роутеры
│   │   ├── projects.py         # CRUD проектов
│   │   └── layouts.py          # CRUD layout/blocks + render + export
│   ├── models/                 # SQLAlchemy ORM
│   │   ├── project.py          # Project
│   │   ├── layout.py           # Layout (width×height)
│   │   └── block.py            # Block (x,y,w,h, type, content, border)
│   ├── services/               # Бизнес-логика
│   │   ├── layout_service.py   # CRUD + render + export
│   │   └── renderer.py         # Псевдографика (Unicode box-drawing)
│   ├── static/                 # Статика
│   │   ├── css/style.css       # Dark theme
│   │   ├── css/editor.css      # Стили редактора (общие для web и static)
│   │   ├── fonts/              # Веб-шрифт JetBrains Mono (полный Regular woff2 + OFL-лицензия)
│   │   ├── editor/index.html   # Статический редактор (без бэкенда)
│   │   └── js/
│   │       ├── alpine.min.js   # Alpine.js (вендор, без CDN)
│   │       ├── core/renderer.js# JS-порт рендерера (static-режим)
│   │       ├── core/store.js   # FetchStore / LocalStorageStore / MemoryStore
│   │       ├── core/history.js # withHistory — undo/redo (snapshot-стеки)
│   │       ├── core/import.js  # parseLayoutJson / prepareImport (импорт JSON)
│   │       └── editor.js       # Alpine.js editor app (общий)
│   ├── templates/pages/        # Jinja2 шаблоны
│   │   ├── base.html
│   │   ├── projects.html
│   │   ├── project.html
│   │   └── editor.html
│   ├── config.py               # Pydantic Settings
│   ├── database.py             # Async engine + session
│   └── main.py                 # FastAPI app + page routes
├── tests/
│   ├── api/                    # API unit-тесты (httpx + TestClient)
│   │   ├── test_projects.py    # CRUD проектов
│   │   └── test_layouts.py     # CRUD layout/blocks + render + export
│   ├── e2e/                    # End-to-end тесты (Playwright)
│   │   ├── conftest.py         # fixture reset_page_state + мобильные профили
│   │   ├── test_editor.py      # Загрузка страниц editor/project/index + static
│   │   ├── test_projects.py    # New Project / New Layout кнопки + форма
│   │   ├── test_drag_drop.py   # Drag-and-drop палитра→холст, перемещение блоков
│   │   ├── test_mobile.py      # Мобильный smoke (iPhone 13/Pixel 7, portrait+landscape)
│   │   ├── test_touch.py       # Touch-ввод (Этап 1, issue #4): выбор/drag/resize/long-press/placement
│   │   └── test_mobile_layout.py # Компоновка на малых экранах (Этап 2, issue #5): листы/хедер/модалка/клавиатура
│   ├── js/test_renderer.js     # Тесты JS-рендерера (node:test)
│   ├── js/test_store.js        # Тесты JS-хранилищ (node:test)
│   ├── js/test_history.js      # Тесты undo/redo-истории (node:test)
│   ├── js/test_editor_keys.js  # Тесты хоткеев Undo/Redo (решение + обработчик) (node:test)
│   ├── js/test_import.js       # Тесты импорта JSON (node:test)
│   ├── js/test_mobile_layout.js # Тесты мобильного каркаса (sheet-состояние, swipe) (node:test)
│   ├── conftest.py             # API-файстуры (async engine + TestClient)
│   ├── test_js_renderer_parity.py # Parity Python↔JS рендереры
│   ├── test_css_baseline.py    # Фиксация мобильного CSS-baseline (dvh/safe-area/брейкпоинты)
│   └── test_renderer.py        # Тесты рендерера (ASCII + HTML-оверлей)
├── scripts/
│   └── bump.sh                 # Релиз: bump минора, тег vX.Y.Z, push
├── pyproject.toml
├── requirements.txt
├── README.md
└── GLOSSARY.md               # Глоссарий терминов проекта
```

## Ключевые концепции

### Блоки

Типы: `box`, `header`, `footer`, `sidebar`, `content`, `button`, `input`, `textarea`, `image`, `divider`, `hline`, `vline`, `text`, `grid`

Стили границ: `solid` (─│), `dashed` (┄┆), `dotted` (┈┊), `double` (═║), `none` — применяются и к рамкам блоков, и к линиям (`hline`/`vline` рисуются символом выбранного стиля)

`button` — особая форма в зависимости от высоты (спецификация в `tasks/0021-0030/0022-button.md`, ревизия — `tasks/0051-0060/0060-button-multiline-autosize.md`):
- `h=1`: `[label        ]`
- `h=2`: `│label        │` + `└──────┘` (без верхней рамки; только ручной resize —
  autosize форму h=2 не генерирует)
- `h>=3`: полная рамка, label в внутренней области (y+1, h-2 строки)
- label — многострочный: word-wrap по внутренней ширине (как `box`/`content`),
  явные `\n` сохраняются; строки, не помещающиеся по высоте, не рисуются
  (рамка рисуется первой и не перезаписывается)
- выравнивание label по умолчанию — `center`/`middle` (в отличие от `box`:
  left/top); настраивается `meta.text_align`/`meta.vertical_align`
- autosize: `button_block_size()` в `renderer.py` / `buttonBlockSize()` в
  `core/renderer.js` — 1 строка (вкл. пустую) с рамкой → `max(3, w+2)×1`,
  N≥2 строк с рамкой → `w+2×(N+2)`, `none` → `w×N` (пустой — 1×1);
  пересчитывается при создании и при обновлении `content`/`border_style`/
  `block_type`; ручной resize сохраняется; `replace_blocks` не пересчитывает
- новый блок: 8×1, label `Button` (размер из fit-функции)

`header` — «прилипает» к верху `box` (todo-0007, реализация — задача 0074):
- условие: дочерний в `box`, у которого **верхняя сторона рамки
  отсекается** верхним краем `box` (относительная `y < 0`; родитель —
  только `box`; `grid` вне scope — там обычный box). `x`/`width` не
  проверяются. Точное касание (`y == 0`, рамка не отсечена) — **не**
  приклеен
- эффективная геометрия (render-time вывод, как перегородки `grid`, не
  изменение данных): `x=0, y=0`, `width` = внутренняя ширина `box`
  (`bw−2`), `height` = сохранённая. Сохранённые `x`/`width` игнорируются,
  пока приклеен (при resize `box` `header` следует за шириной); применяются
  после отклейки (`y >= 0` — обычный box в сохранённой позиции/ширине)
- рамка: без верхней/левой/правой сторон; только нижняя линия на всю
  внутреннюю ширину (символ — свой `border_style` `header`'а) в последней
  строке эффективного прямоугольника. Рисуется, только если
  `ch <= inner_h` и `border_style != none` (при `ch > inner_h` линия
  клипнута — нижнюю границу задаёт рамка `box`)
- junctions `├`/`┤` (style map `box`'а) на рамке в строке `py+ch` — рисует
  **родитель** (ребёнок клипнут во внутреннюю область и не может дописать
  клетки рамки; паттерн frame-узлов `grid`, 0063). Только если линия
  рисуется **и** у `box` есть рамка (`border_style != none`)
- контентная область: полная ширина × `ch−1` строк над линией (× `ch` при
  `border_style == none`); word-wrap + `meta.text_align`/`vertical_align`,
  fill, hint `[header]` — как у `box`. `ch == 1` — только линия
- новый блок: 20×3, контент `[header]` (дефолт не меняется)
- sticky-ресайз (0080, todo-0010): при ресайзе `box` редактор сохраняет
  якорь — сохранённый `y' = min(y + N, −1)`; ресайз самого `header`
  пишет только `height`; `box` с приклеенными детьми клампится к 4×4

`footer` — «прилипает» к низу `box` (todo-0008, реализация — задача 0075;
зеркало `header`, код attached-рендера общий — сторона из типа):
- условие: дочерний в `box`, у которого **нижняя сторона рамки
  отсекается** нижним краем `box` (относительная `y + h > inner_h`;
  родитель — только `box`; `grid` вне scope — там обычный box).
  `x`/`width` не проверяются. Точное касание (`y + h == inner_h`, рамка
  не отсечена) — **не** приклеен
- эффективная геометрия (render-time вывод, не изменение данных): `x=0`,
  `y = inner_h − h`, `width` = внутренняя ширина `box` (`bw−2`),
  `height` = сохранённая. Сохранённые `x`/`y`/`width` игнорируются, пока
  приклеен (при resize `box` `footer` следует за шириной и нижней
  границей); применяются после отклейки (`y + h <= inner_h` — обычный box
  в сохранённой позиции/ширине)
- рамка: без нижней/левой/правой сторон; только верхняя линия на всю
  внутреннюю ширину (символ — свой `border_style` `footer`'а) в первой
  строке эффективного прямоугольника. Рисуется, только если
  `ch <= inner_h` и `border_style != none` (при `ch > inner_h` линия
  клипнута — верхнюю границу визуально задаёт рамка `box`)
- junctions `├`/`┤` (style map `box`'а) на рамке в строке
  `py+1+inner_h−ch` — рисует **родитель** (ребёнок клипнут во внутреннюю
  область и не может дописать клетки рамки; паттерн frame-узлов `grid`,
  0063). Только если линия рисуется **и** у `box` есть рамка
  (`border_style != none`)
- контентная область: полная ширина × `ch−1` строк под линией (× `ch` при
  `border_style == none`); word-wrap + `meta.text_align`/`vertical_align`,
  fill, hint `[footer]` — как у `box`. `ch == 1` — только линия
- новый блок: 20×3, контент `[footer]` (дефолт не меняется)
- sticky-ресайз (0080, todo-0010): при ресайзе `box` редактор сохраняет
  якорь — сохранённый `y' = max(y + N, inner_h' − h + 1)`; ресайз самого
  `footer` пишет только `height`

`sidebar` — «прилипает» к левому/правому краю `box` (todo-0009, реализация
— задача 0077; зеркало `header`/`footer`, код attached-рендера общий —
сторона из типа + `attached_side` left/right):
- условие: дочерний в `box`, у которого **левая** (`x < 0`) или **правая**
  (`x + w > inner_w`) сторона рамки отсекается боковым краем `box`
  (родитель — только `box`; `grid` вне scope — там обычный box). Точное
  касание (`x == 0` / `x + w == inner_w`, рамка не отсечена) — **не**
  приклеен. Отсечены оба бока (`w > inner_w`) → приоритет **левый**
  (tie-break)
- эффективная геометрия (render-time вывод, не изменение данных):
  `x = 0` (left) / `x = inner_w − w` (right), `y = 0`, `width` =
  сохранённая, `height` = внутренняя высота `box` (`bh−2`). Сохранённые
  `y`/`height` игнорируются, пока приклеен (при resize `box` `sidebar`
  следует за высотой); применяются после отклейки
- рамка: без верхней/нижней и прилегающей боковой сторон; только линия на
  всю внутреннюю высоту (символ — свой `border_style` `sidebar`'а) в
  крайней колонке эффективного прямоугольника (правой для левого, левой
  для правого). Рисуется, только если `cw <= inner_w` и
  `border_style != none` (при `cw > inner_w` линия клипнута)
- junctions `┬`(верх)/`┴`(низ) на рамке `box` в колонке линии — рисует
  **родитель** (ребёнок клипнут во внутреннюю область; паттерн
  frame-узлов `grid`, 0063); при mismatch стиля линии и рамки `box` —
  смешанные `╤╥` (верх) / `╧╨` (низ) (`_attached_v_junction`). Только
  если линия рисуется **и** у `box` есть рамка (`border_style != none`)
- контентная область: `w−1` колонок с дальней от линии стороны × полная
  внутренняя высота; word-wrap + `meta.text_align`/`vertical_align`,
  fill, hint `[sidebar]` — как у `box`. Выравнивание дефолт `top`/`left`
  (как у `box`, без type-override)
- пересечение с `header`/`footer` в углу (`_dominant_corner`; **без**
  meta-флага — решает z-order): критерий «away» считается по
  **эффективным** (растянутым) прямоугольникам, а не по сохранённым
  `x`/`y`. Так как приклеенный `header`/`footer` тянется на всю
  внутреннюю ширину, а `sidebar` — на всю внутреннюю высоту, их
  эффективные прямоугольники **всегда пересекаются** → доминанта
  решается `order`-ом (больший побеждает); ничья → **горизонтальный**
  (`header`/`footer`) доминирует (классический app-chrome). Сохранённая
  позиция «от угла» больше не задаёт доминанту: раньше «away» по
  сохранённым координатам мог развести физически пересекающиеся блоки
  (двойная рамка в углу). Подчинённый
  усекается так, чтобы тело начиналось на клетку **за** линией доминанта
  (не затирает её); T-узел встречи рисуется **на** линии доминанта
  (`_two_line_junction`) **после** детей (перекрывает концы линий).
  Глиф узла: одинаковые стили → style-map; `solid`×`double` → смешанный T
  по стилю **стебля**, а не только доминанты (`╤╥` вниз / `╧╨` вверх —
  горизонтальная through-линия; `╞╟` вправо / `╡╢` влево — вертикальная),
  так что подчинённая линия сохраняет свою толщину у встречи (0079);
  dashed/dotted → откат к глифу through-линии. Border-junction на
  усекаемом конце не рисуется. Если блок усекают с обеих противоположных сторон (`header`+
  `footer` давят на `sidebar`; `header`/`footer` между двумя `sidebar`),
  каждое усечение сохраняет **текущий** противоположный край eff-прямоугольника,
  а не внутреннюю границу `box` — иначе линия перерастает линию chrome в
  соседний блок (0078)
- новый блок: 12×16, контент `[sidebar]` (дефолт изменён с 20×3 —
  `_blockDefaults`; стор/API размера не задают, generic 20×3 не трогает);
  drop в `box` приснапывается к ближайшему боку (`x=-1` / `inner_w−w+1`,
  `y=0`, `height=inner_h`)
- sticky-ресайз (0080, todo-0010): при ресайзе `box` редактор сохраняет
  якорь — левый `x' = min(x + M, −1)`, правый
  `x' = max(x + M, inner_w' − w + 1)`; ресайз самого `sidebar` пишет
  только `width`

`text` — autosize по размеру содержимого (спецификация в `tasks/0041-0050/0049-text-block-autosize.md`):
- по умолчанию без рамки (`border_style=none`), минимальный размер 1×1
- размер = размер текста (самая длинная строка × число строк, перенос слов не
  применяется; пустой текст — 1 строка) + рамка (1 клетка с каждой стороны,
  если стиль ≠ `none`): `text_block_size()` в `renderer.py` / `textBlockSize()`
  в `core/renderer.js`
- пересчитывается при создании и при обновлении `content`/`border_style`/
  `block_type`; ручной resize (только x/y/width/height) сохраняется до
  следующего изменения содержимого; `replace_blocks` (undo/redo) размер не
  пересчитывает — восстанавливает сохранённый как есть

`divider` — мультилинейный разделитель (вариант E, спецификация в
`tasks/backlog/todo-0003-divider-design.md`):
- линия на каждой строке сохранённого размера (символ по `border_style`,
  `none` — невидима), подпись (content) строками как есть поверх линии
  (без word-wrap и схлопывания пробелов), каждая строка выравнивается
  независимо (`meta.text_align`, дефолт `center`), блок подписи
  сдвигается вертикально в пределах сохранённой высоты
  (`meta.vertical_align`, дефолт `middle` — в отличие от `box`, где
  дефолт `top`)
- новый блок: 30×1, подпись `[divider]`
- autosize только роста: при создании/обновлении `width = max(width, самая
  длинная строка)`, `height = max(height, число строк)`; сжатие при
  уменьшении контента не выполняется (в отличие от `text`); ручной resize
  свободный (min 1×1); `replace_blocks` размер не пересчитывает
- дети не поддерживаются (атомарный элемент); arrows/fill не применяются
- HTML-оверлей — сегменты линии (до 2 div на строку вокруг подписи), т.к.
  оверлей лежит поверх ASCII-слоя

`grid` — сетка-контейнер (вариант 1, спецификация в
`tasks/backlog/todo-0005-grid-design.md`):
- внешняя рамка + внутренние перегородки: число колонок/рядов —
  `meta.cols`/`meta.rows` (дефолт 3/2, некорректное значение → дефолт);
  эффективное число клампится к внутренней области (каждая колонка/строка
  ≥ 1 клетки), остаток распределяется `i*inner_w // eff_cols`
- обратная совместимость (0069): перегородки рисуются только у grid **с
  структурой** — валидный `meta.cols` **или** `meta.rows` (positive int;
  `grid_has_structure()`/`gridHasStructure()`). Grid без структуры
  (старые макеты, созданные до 0061, когда `grid` был plain box)
  рендерится как обычный box: рамка + hint `[grid]` + дети, без
  перегородок и ручек. Структура инжектится при **создании**
  (`grid_create_meta()`/`gridCreateMeta()`, дефолт 3/2): API create,
  API batch create, static store `createBlock`/`batchBlocks`; в
  update/`replaceState` **не** инжектится — legacy grid остаётся legacy,
  undo/redo восстанавливает meta как есть. Панель свойств legacy grid
  показывает **1/1** (эффективная структура — ноль перегородок), а не
  дефолт 3/2 (`readPropValue` в `core/properties.js`); первое
  изменение cols/rows материализует структуру — нетронутое измерение
  сидится в 1 (`applyPropValue` в `editor.js`), т.е. панель всегда
  показывает отрисованный размер (Cols 1→3 рендерит 3×1, не 3×2)
- кастомные ширины/высоты (0067): `meta.col_widths`/`meta.row_heights` —
  массивы целых ширин колонок/высот строк (по одному на колонку/строку).
  Отсутствует/некорректный массив (не список, длина ≠ eff, элемент < 1) →
  равномерный split (назад-совместимо). Позиции перегородок — префиксные
  суммы с клампом `min(x[-1]+w, total-(n-i))`: каждая колонка/строка
  держит ≥ 1 клетки, **последняя впитывает дельту** (sum < total —
  расширяется, sum > total — сжимается до 1). Вычисляется в
  `grid_split()`/`gridSplit()` (общий код span-подавления и ручек);
  span (0062–0068) работает на неравном split без изменений
- структурный элемент: `content` и hint `[grid]` не рендерятся; fill
  рисуется под перегородками; дети рендерятся поверх перегородок
  (внутренность ребёнка прозрачна — перегородка видна сквозь неё)
- span (0062, уточнено в 0064, пересмотрено в 0065, уточнено в 0066,
  уточнено в 0068):
  span-область ребёнка — объединение **целых ячеек**, которые его
  прямоугольник задевает (0064; не сам прямоугольник: ребёнок,
  задевающий ячейки 1–2, занимает их целиком, включая участки вне его
  рамки). Касание границы асимметрично (0068): левая/верхняя граница,
  упирающаяся в границу ячейки, засчитывается (рамка ребёнка рисуется
  поверх неё, 0066), правая/нижняя — нет (его рамка на клетку короче
  границы, которая остаётся нарисованной). Внутри области перегородка
  гасится **только там, где её реально пересекает ребёнок** (0065),
  причём пересечение **с левой/верхней граничной клеткой включительно**
  (0066): перегородка под самой левой/верхней границей ребёнка
  считается пересечённой (рамка ребёнка рисуется поверх неё).
  Вертикальная — по span-строкам, только если ребёнок её перешагивает;
  горизонтальная — по span-колонкам, только если перешагивает; клетка
  на пересечении — только если перешагивает обе. Т.е. span-ячейка
  сохраняет границы ячеек, которые ребёнок не пересекает. Вычисляется
  в `_draw_grid()`/`drawGrid()`: для каждого ребёнка (абс. half-open,
  кламп к внутренней области, тот же оригин `parent.x+1+c.x`) —
  задеваемые колонки/ряды по `col_x`/`row_y`
  (`col_x[i] < ix1 and col_x[i+1] >= ix0` — half-open прямоугольник
  против замкнутого диапазона ячейки), span-прямоугольник = bounding
  box этих ячеек, `crossed_v`/`crossed_h` = множества перегородок,
  которые прямоугольник пересекает (`rx0 <= p < rx1` / `ry0 <= q < ry1`);
  `covered(px,py)` — клетка в span-области и (верт. перегородка в
  `crossed_v` и не-горизонтальная или в `crossed_h`) или
  (горизонтальная в `crossed_h` и не-верт. или в `crossed_v`);
  подавление в момент отрисовки (fill/пробел под пропущенной клеткой
  не трогаются)
- frame-узлы и junctions (0063): рисуются по реально отрисованным
  сегментам вокруг них — подавленный span-ом сегмент деградирует узел
  (┬ → ─, ├ → │, ┼ → ├/┬/│/─, таблица `_grid_junction()`/`gridJunction()`
  по 4 «рукам», включая углы при частичном span-е), «торчащих» концов
  линий у span-ячейки нет; junction под ребёнком (клетка покрыта) не
  рисуется
- `border_style=none` → без внешней рамки, перегородки — solid
- контейнер (как `box`): `_findDropContainer()` в `editor.js` принимает
  `box` и `grid`; autosize отсутствует (все `normalize*` для grid
  early-return)
- новый блок: 24×8, без контента; панель свойств — секция Grid
  (`cols`/`rows`, number, primary)
- ручки внутренних границ (0067, только редактор): при одиночном
  выделении grid на каждой перегородке — ручка (`.grid-handle--v`/`--h`
  в `editor.html`/`static/editor/index.html`, getter `gridHandles` в
  `editor.js`). Drag сдвигает перегородку (live-превью — сама ручка,
  ASCII перерисовывается на commit: mouseup → `updateBlock` →
  `refreshRender`); commit пишет `meta.col_widths`/`row_heights`.
  Кламп: колонка/строка ≥ 1 клетки. В точке пересечения верхняя —
  горизонтальная ручка (рендерится после вертикальных). Смена
  `cols`/`rows` трансформирует кастомные ширины (`gridReshapeWidths`
  в `core/renderer.js`, только редактор): рост — последняя колонка
  делится пополам (floor/ceil; если последняя 1 — заём у ближайшего
  более широкого левого соседа; все 1 → равномерный), сжатие —
  последние две сливаются; без кастомных ширин — ничего

Дерево: `Block.parent_id → Block.children`, хранится в SQLite.

### Рендерер

`PseudoGraphicRenderer` — преобразует дерево блоков в ASCII-арт на сетке.
- Класс `RenderBlock` — плоское представление для рендера
- `render_simple()` — convenience-метод из raw dicts
- `render()` — рисует на 2D-сетке, обрабатывает вложенность

### Статический режим

Редактор работает без бэкенда: `static/editor/index.html` открывается
напрямую в браузере (даже через `file://`), макет хранится в localStorage.

- `core/store.js` — единый интерфейс хранилища: `FetchStore` (API, web-режим),
  `LocalStorageStore` (static-режим, persist в localStorage, key
  `boxframe.static.layout`, `options.storage` — для тестов) и `MemoryStore`
  (in-memory, fallback); `editor.js` не знает о fetch. `clear()` (очистка
  всего макета) есть только у memory/local-сторов
- `core/renderer.js` — JS-порт `services/renderer.py`: ASCII + HTML-оверлей;
  вывод должен совпадать с Python побайтово (parity-тесты)
- Режим определяется по `data-layout-id` в DOM: есть → `FetchStore`,
  нет → `LocalStorageStore`
- Блоки в JS — плоский список с `parent_id` (x/y детей — относительные,
  как в БД); константы `BLOCK_TYPES`/`BORDER_STYLES` дублируются в
  `core/renderer.js` (держать в синхроне с `models/block.py`)

### API

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/projects/` | Список проектов |
| POST | `/api/projects/` | Создать проект |
| GET | `/api/projects/{id}/info` | Метаданные + доступные типы |
| GET | `/api/projects/{id}/export` | Экспорт проекта (layout'ы + блоки) в JSON-файл |
| POST | `/api/projects/import` | Импорт проекта из JSON (новый проект, свежие id) |
| DELETE | `/api/projects/{id}` | Удалить проект |
| POST | `/api/projects/{id}/layouts` | Создать layout |
| GET | `/api/layouts/{id}` | Layout + блоки |
| POST | `/api/layouts/{id}/blocks` | Добавить блок |
| PUT | `/api/layouts/{id}/blocks/{bid}` | Обновить блок |
| DELETE | `/api/layouts/{id}/blocks/{bid}` | Удалить блок |
| DELETE | `/api/layouts/{id}/blocks` | Удалить все блоки (layout остаётся) |
| PUT | `/api/layouts/{id}/blocks` | Полная замена набора блоков (undo/redo; id из payload сохраняются) |
| GET | `/api/layouts/{id}/render` | ASCII + HTML preview |
| GET | `/api/layouts/{id}/export` | JSON / Markdown / ASCII |

### Фронтенд

- **HTMX** — серверные рендеры страниц, без SPA
- **Alpine.js** — реактивность редактора (`x-data="editorApp()"`), подключается локально (`static/js/alpine.min.js`)
- **Редактор** — сайдбар (палитра + список элементов) + canvas-превью; общий для web- и static-режимов
- **Undo/Redo** — `core/history.js`: `withHistory(store)` оборачивает store,
  хранит snapshot-стеки (без лимита) и восстанавливает состояние через
  `replaceState` (local) / batch `PUT /blocks` (web). Снапшот берётся из
  кэша состояния (seed от `load()`, синк от результатов мутаций) — без
  доп. запросов. Coalescing: consecutive-обновления одного блока в окне
  500 мс = одна запись. Хоткеи Ctrl+Z / Cmd+Z (отменить), Ctrl+Shift+Z /
  Cmd+Shift+Z и Ctrl+Y (повторить) — разбор по `event.code` с фолбэком на
  `event.key` (раскладка/регистр), Alt-комбинации не перехватываются; в
  текстовом контексте (`isTextEditingContext`: текстовые типы `<input>`,
  `<textarea>`, `<select>`, contenteditable — по target **или**
  `document.activeElement`) клавиши остаются нативным undo/redo текста и не
  трогают документ. Чистые хелперы решения — `undoRedoAction` /
  `isTextEditingElement` / `isTextEditingContext` в `editor.js`. Кнопки
  `.undo-btn`/`.redo-btn` синхронны со стеками через `onChange`
  (`undoCount`/`redoCount` → `:disabled`) и вызывают те же `undo()`/`redo()`
- Экспорт: скачивание файла (JSON/MD/ASCII)
- **Импорт** — кнопка Import открывает скрытый `input[type=file]`; выбранный
  JSON разбирается `core/import.js` (`parseLayoutJson` — вложенный экспорт
  `type`/`metadata`/`children` → плоский список `block_type`/`meta`/`parent_id`,
  `order` сохраняется или присваивается по порядку документа) и применяется
  через `store.replaceState` (одна запись undo/redo). Если редактор не пуст —
  `confirm`: OK = добавить блоки поверх существующих (`prepareImport` в режиме
  `add`: новые id, order сдвинут выше текущего максимума), Cancel = заменить
  всё содержимое (режим `replace`). Экспорт JSON несёт `order` (добавлен для
  корректного round-trip z-порядка).

## Соглашения

- **Python:** 100 символов строка, type hints, dataclasses для DTO
- **Именование:** snake_case для кода, kebab-case для URL
- **Тесты:** `tests/test_<module>.py`, pytest
- **БД:** асинхронная SQLAlchemy 2.0+, `async_session` через Depends
- **Безопасность:** CSRF не требуется (не авторизован), валидация через Pydantic
- **Обратная совместимость:** Макеты, созданные в предыдущих версиях, должны отображаться в новой версии так же, как раньше. 
  Отход от этого правила должен оговариваться отдельно и согласован с пользователем.   

## Типичные задачи

### Добавить новый тип блока

1. Добавить в `BLOCK_TYPES` в `models/block.py` **и** в `static/js/core/renderer.js`
2. Добавить обработку в `renderer.py` и `core/renderer.js` (если нужна особая отрисовка)
3. Добавить кнопку в палитру `editor.html`
4. Добавить тесты в `tests/test_renderer.py` **и** `tests/js/test_renderer.js`

### Изменить API

1. Добавить роут в `api/layouts.py` или `api/projects.py`
2. Обновить `LayoutService` при необходимости
3. Добавить Pydantic-схему (create/update/out)
4. Протестировать через `httpx` в pytest

### Изменить рендерер

1. Править `services/renderer.py` **и** `static/js/core/renderer.js`
   (порт должен давать идентичный вывод)
2. Убедиться, что `render_simple()` и `render()` согласованы
3. Добавить/обновить тесты в `tests/test_renderer.py` **и** `tests/js/test_renderer.js`
4. Прогнать parity-тесты: `pytest tests/test_js_renderer_parity.py`
5. Проверить, что `LayoutService.render_layout()` использует новый рендер

### Добавить страницу

1. Создать шаблон в `templates/pages/`
2. Добавить route в `main.py`
3. Добавить ссылки в существующие шаблоны

### Релиз (bump минорной версии)

- Команда агента `/bump` (`.qwen/commands/bump.md`) — обёртка над `scripts/bump.sh`
- `bash scripts/bump.sh` — bump минора в `pyproject.toml`, commit
  `chore(release): bump version to X.Y.0`, тег `vX.Y.0`, push ветки и тега
- `bash scripts/bump.sh --dry-run` — предпросмотр без изменений
- Версия живёт только в `pyproject.toml` (`boxframe/__init__.py` читает её
  через `importlib.metadata`)

## Запуск

```bash
pip install -r requirements.txt
uvicorn boxframe.main:app --reload
# http://localhost:8000
```

Тесты:
```bash
pytest tests/ --ignore=tests/e2e -v   # unit + API (включая test_css_baseline.py)
node --test "tests/js/*.js"           # JS-рендерер (нужен Node.js)
pytest tests/e2e/ -v                  # e2e: нужен запущенный сервер на :8000
                                      # (в т.ч. мобильные профили test_mobile.py)
```

Внимание: e2e и API-тесты запускать **раздельными командами** (playwright
sync API конфликтует с pytest-asyncio в одном процессе). Мобильные e2e
профили (iPhone 13/Pixel 7, portrait+landscape) фиксированы в
`tests/e2e/conftest.py` (нужен Chromium: `playwright install chromium`).
В `publish.yml` e2e не запускаются — для них нужен отдельный job с браузером
и запущенным сервером (см. `tasks/0081-0090/0089-mobile-baseline-stage0.md`).

### Мобильный CSS-baseline (Этап 0, issue #3)

Брейкпоинты — соглашение (см. комментарий в начале `static/css/editor.css`):
`xs ≤480`, `sm ≤767`, `md 768–1023`, `lg ≥1024`. Мобильные правила добавлять
только в эти диапазоны (ad-hoc ширины не вводить). Viewport-units — пары
`…vh; …dvh;` (dvh с фолбэком); хедеры падируются `env(safe-area-inset-*)`
(базовые отступы — в CSS custom properties, чтобы media-запросы их не затирали);
во всех entry-точках `viewport-fit=cover` без `user-scalable=no`. Инварианты
фиксирует `tests/test_css_baseline.py` (проходит без браузера). Touch-ввод/
компоновка/зум — вне baseline (этапы #4–#7).

### Компоновка на малых экранах (Этап 2, issue #5)

Мобильный каркас живёт в одном комбинированном медиа-блоке `editor.css`
(`(max-width: 767px), (max-width: 1023px) and (orientation: landscape)`) —
ландшафт телефона шире sm, поэтому условие комбинированное; отдельный
landscape-блок уточняет листы до боковых drawer'ов. Состояние листов — в
`editor.js`: `mobileSheet` (`'palette' | 'elements' | 'props' | null`) и
геттер `sheetClasses` (корень `.editor-root` получает `sheet-*` класс;
ровно один, `sheet-none` = свёрнуто). Правила:

- Сайдбар — bottom-sheet (overlay, `position: fixed`, `max-height: 38dvh`),
  полоса табов `.mobile-tabs` — sticky-хендл; палитра и список элементов —
  один скроллируемый лист. Лист свойств (`sheet-props`) прячет секции
  сайдбара и садится над полосой табов.
- Панель свойств на узком экране — bottom-sheet на всю ширину
  (`max-height: 26dvh`); `propsPanelStyle` возвращает `''` (позиционирует
  CSS), чтобы не тягаться со стилями. `_isNarrow()` зеркалит медиа-условия.
- Модалка всех свойств: во всю ширину, прижата к низу, одноколоночная
  (Geometry остаётся 3-колоночной), закрывается тапом по затемнению
  (overlay ловит клики только на узких) и свайпом вниз по шапке
  (`startModalDrag` → `modalSwipe`).
- Клавиатура: `visualViewport` → `--kb-inset` (custom property), на него
  опираются `bottom`/`max-height` листов; фокус поля скроллит его в зону
  видимости.
- Компактный хедер: у текстовых кнопок двойники `.btn-icon`/`.btn-label`
  (иконка на узких, подпись на широких), доступное имя — `aria-label`;
  breadcrumb свёрнут (`.breadcrumb__path`). `copyRaw()` пишет в `.btn-label`,
  а не в `textContent` кнопки (иначе сотрёт двойники).

Критерий «холст ≥60% вьюпорта при открытом листе» обеспечивается клампами
(38dvh сайдбар, 26dvh лист свойств) и drawer'ами `min(300px, 38vw)` в
ландшафте. Инварианты CSS/разметки фиксирует `tests/test_css_baseline.py`
(включая синхронность разметки двух entry-точек), поведение —
`tests/e2e/test_mobile_layout.py`, DOM-логика — `tests/js/test_mobile_layout.js`.

## Чего НЕ делать

- Не менять формат псевдографики — это ядро продукта (AI-readable format)
- Не расхожить Python- и JS-рендереры — формат один; править оба + оба
  набора тестов + parity
- Не добавлять авторизацию в MVP
- Не использовать сборщики (Webpack/Vite) — HTMX рендерит на сервере,
  JS-файлы — обычные скрипты (должны работать из `file://`)
- Не менять SQLite на другую БЗ без веской причины (MVP-файловая БД — фича)
