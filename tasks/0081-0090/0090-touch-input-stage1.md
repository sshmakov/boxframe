# Суть проблемы

Взаимодействие с холстом и палитрой было построено исключительно на мышиных
событиях и HTML5 Drag-and-Drop: `mousedown/mousemove/mouseup` на холсте и
ручках, `dragstart/dragover/drop` для палитры, инлайн-редактирование только
по `dblclick`, мультивыделение — только по Shift/Ctrl. На тач-устройствах
(iPhone SE / Pixel 7) это неработоспособно: HTML5 DnD не срабатывает, hover-
ручки ресайза не показываются, нет способа вызвать мультивыбор или
редактирование текста, а мелкие контролы (< 44px) и поля с `font-size < 16px`
вызывают промахи и авто-зум iOS.

Аудит (issue #4, HEAD `c869e25`): Pointer Events/touch в `boxframe/static/`
не использовались нигде (только `cursor: pointer`/`pointer-events` в CSS).

# Задача

Этап 1 (touch-ввод) из роадмапа #2 (issue #4). Не трогая пан/зум (этап #6)
и компоновку панелей (этап #5):

1. **Единый код-путь на Pointer Events** (`pointerdown/pointermove/pointerup`
   + `setPointerCapture`) для холста, drag блоков, marquee, resize-handle /
   sel-resize, grid-handles и перетаскивания модалки. Обе разметки
   (`templates/pages/editor.html`, `static/editor/index.html`) переведены с
   `@mousedown` на `@pointerdown`. HTML5 DnD палитры оставлен для мыши
   (обратная совместимость desktop-e2e), для тача добавлен параллельный путь.
2. **`touch-action`**: `pan-x pan-y` на холсте в idle (остаётся скроллером),
   `none` на время геста (класс `.is-interacting` навешивается императивно в
   `pointerdown`, снимается по завершении). У ручек (`resize-handle`,
   `sel-resize`, `grid-handle`) — `touch-action: none`.
3. **Touch-цели ≥ 44px**: невидимые расширенные хит-зоны (`::before`,
   квадрат 44px) у `resize-handle`, `sel-resize`, `grid-handle`, `order-btn`,
   `delete-block`, close-кнопок; `min-height: 44px` у `palette-btn`, `btn-sm`,
   `action-btn`, `style-btn`, `block-item`, `dropdown__item` на sm (≤767).
   Хит-зоны на КАНВАС-ручках ограничены `@media (hover: none), (pointer:
   coarse)` — мышь сохраняет точный 14px/6px таргет (нет регрессий e2e).
4. **Ручки по выделению, а не по hover**: JS-hover-toggling (`mouseenter/
   mouseleave` + класс `.visible`) удалён; раскрытие `resize-handle` — чистый
   CSS в `@media (hover: hover)`. Все hover-аффордансы (`palette-btn`,
   `block-item`, `order-btn`, `sel-resize`, `grid-handle`, close, `action-btn`,
   `style-btn`) обёрнуты в `@media (hover: hover)` — на таче нет «залипшего»
   hover после тапа. Подсветка блока из списка элементов переведена с
   `@mouseenter/@mouseleave` на Pointer Events (`onRowPointerEnter/Leave` —
   только мышь; `onRowPointerDown` — тап подсвечивает блок на ~1.2с и
   подсветка гаснет сама), иначе синтезированные тапом mouse-события оставляли
   бы постоянный outline на канвасе.
5. **Палитра на тач**: тап = добавить в (1,1); drag пальцем = placement-drag
   на холст; long-press (~500ms) = **placement mode** (тип взведён, следующий
   тап по холсту создаёт блок в точке). HTML5 DnD для мыши не тронут.
6. **Порог drag**: 3px для мыши/пера, ~10px для тача (`_dragThreshold()`).
7. **Мультивыбор без Shift**: long-press по блоку на таче переключает его в
   мультивыбор (`toggleSelect`).
8. **Инлайн-редактирование**: явная кнопка **Edit text** в панели свойств
   (`editSelectedText` → `startTextEdit`, тот же путь, что `onCanvasDblClick`);
   двойной тап по блоку оставлен бонусом. `canEditText()` — единый критерий
   (линии/grid не редактируются).
9. **Поля ввода**: `font-size: 16px` на sm ( editor fields + page inputs)
   против авто-зума iOS; `inputmode="numeric"` у number-полей (`properties.js`).

# Решение

- `editor.js`: новые поля состояния (`pointerType`, `longPressTimer`,
  `placementType`, `palettePending`, `paletteTapHandled`, `lastTapBlockId/At`).
  Глобальные слушатели — `pointerup`/`pointercancel`/`pointermove` на
  `document`. Хелперы: `_dragThreshold`, `_armLongPress/_cancelLongPress`,
  `_capturePointer`, `_setCanvasInteracting`. Общий `_createBlockAt(type, gx,
  gy)` — placement для mouse-drop, touch-drag и placement mode (snapping
  attached-chrome сохранён). Палитра: `onPalettePointerDown` (тач) +
  `onPaletteClick` (guard `paletteTapHandled` против двойного добавления при
  синтезированном клике).
- CSS: `touch-action` на холсте/ручках, хит-зоны, hover-gating, 44px/16px в
  sm-диапазоне (брейкпоинты из #3).
- Разметки: `@pointerdown` вместо `@mousedown`, кнопка Edit text, placement
  hint, `inputmode` в number-поле.

# Критерии приёмки (из #4)

- На iPhone SE / Pixel 7 (portrait/landscape) можно выбрать блок, переместить,
  изменить размер, изменить содержимое, добавить блок из палитры и отменить —
  без случайных срабатываний.
- Все интерактивные элементы ≥ 44×44px; фокус в поле не зумит страницу.
- Работает в web- и static-режиме (обе разметки), без регрессий для мыши
  (desktop e2e проходят).

# Тесты

- `tests/test_css_baseline.py` — новые инварианты Этапа 1 (без браузера):
  `touch-action` холста/ручек, hover-gating, 44px хит-зоны, `min-height:44px`
  на sm, `font-size:16px` полей, `inputmode="numeric"`.
- `tests/js/test_editor.js` — чистые хелперы: `_dragThreshold`, `canEditText`,
  `startTextEdit`/`editSelectedText`, `setPlacementType`/`cancelPlacement`,
  guard `onPaletteClick`, `_createBlockAt` (canvas + parent-in-box).
- `tests/e2e/test_touch.py` — поведение на тач-контексте (Pixel 7):
  тап-выбор, drag-перемещение, long-press мультивыбор, resize за sel-handle,
  Edit text, placement mode, 44px таргеты, 16px шрифт поля. Синтетические
  `PointerEvent(pointerType:'touch')` (Playwright touchscreen умеет только
  тапы).

# Что НЕ трогали

- Рендереры (`renderer.py`/`renderer.js`) — формат псевдографики не менялся,
  parity не затронут.
- Пан/зум холста (этап #6), компоновку панелей (этап #5).
- HTML5 DnD палитры для мыши и `@dblclick` (бонус desktop).
