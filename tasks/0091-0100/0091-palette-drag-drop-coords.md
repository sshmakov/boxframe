# Суть проблемы

Регрессия мышиного drag-and-drop палитра→холст после MR #9 (touch input,
issue #4) и MR #10 (mobile layout, issue #5) в `develop`:

- компонент, перетаскиваемый мышью с палитры на холст, вставляется всегда в
  `(0,0)` — координаты точки drop теряются.

Бисект по диффам MR #9 (`846bf2b`): коммит перевёл глобальные слушатели
холста с `mousemove`/`mouseup` на Pointer Events и добавил обработчик
`pointercancel` → `_onGlobalPointerUp`. По спецификации Pointer Events
браузер стреляет `pointercancel` сразу после `dragstart`, когда жест мыши
над `draggable`-элементом конвертируется в операцию HTML5 drag-and-drop.

Гонка событий:

1. `dragstart` на кнопке палитры → `dragMode = 'palette'`;
2. `pointercancel` (сразу после dragstart, точка — палитра) →
   `_onGlobalPointerUp` попадает в ветку «touch palette drag»:
   `_pixelToGrid` по координатам cancel (палитра левее/выше холста,
   `Math.max(0, …)` клампит отрицательные смещения) → блок создаётся в
   `(0,0)`, `dragMode` сбрасывается;
3. реальный `drop` на холсте видит `dragMode !== 'palette'` и выходит рано —
   координаты drop не применяются.

Существующий e2e `test_drag_drop.py` использовал `page.drag_to`
(синтетический DnD без `pointercancel`) и проверял только число блоков
(`count == 1`), которое багнутый путь тоже выполнял — регрессия не
ловилась.

# Задача

Вернуть мышиному drag-and-drop сохранение координат точки drop, не
отрегрессировав touch-путь MR #9 и мобильный каркас MR #10 (touch-цели
≥44px, long-press мультиселект, placement mode, selection-frame, inline
Edit, landscape drawer, `--kb-inset`; мобильный CSS только под медиа-
запросами; синхронность `editor.html`/`index.html`; `aria-label`/`title`).

# План работ

- [x] Бисектить диффы MR #9/#10 (editor.js, editor.css, шаблоны, палитра)
- [x] Найти причину: `pointercancel` после `dragstart` завершает мышиный
      palette-drag раньше `drop`
- [x] Фикс в `editor.js`: `_onGlobalPointerUp` игнорирует `pointercancel`
      мышиного/pen palette-drag (жест завершают `drop` + `dragend`)
- [x] Node-тесты на гонку (`tests/js/test_palette_drag.js`, 4 теста)
- [x] Новый e2e: мышиный drag палитры в ~(300, 200) с проверкой координат
      блока (`tests/e2e/test_palette_drag_coords.py`)
- [x] pytest (без e2e) 471 passed; node --test 504 passed; node --check чистый

# Исследование

- Событийная модель HTML5 DnD + Pointer Events: для мышиного жеста над
  `draggable` браузер отменяет pointer-жест (`pointercancel` сразу после
  `dragstart`) и дальше генерирует только drag-события
  (`dragover`/`drop`/`dragend`); `pointerup` для такого жеста не приходит.
- Для touch HTML5 DnD не запускается, и `pointercancel` означает «жест
  забрал браузер» (скролл) — его по-прежнему нужно обрабатывать как
  прерывание (ветка touch в `_onGlobalPointerUp` сохранена как была).
- `e.pointerType` есть у реальных PointerEvent; синтетические события
  node-тестов могут не иметь его — фолбэк на `this.pointerType`,
  записанный на pointerdown (`_isMouseGesture`).
- Chrome в песочнице агента не запускается (SIGTRAP), e2e исполняется только
  в CI/на машине с браузером; логика гонки зафиксирована node-тестами,
  которые на develop (без фикса) падают 3/4 — тест воспроизводит баг.

# Выполнение задачи

Сделан точечный фикс в `boxframe/static/js/editor.js`:

- новый хелпер `_isMouseGesture(e)` (mouse/pen vs touch с фолбэком на
  `pointerType` жеста);
- в `_onGlobalPointerUp` до ветки создания блока: если
  `dragMode === 'palette'` и жест мышиный/pen — ранний выход, `pointercancel`
  не трогает состояние; создание выполняет `onCanvasDrop`, состояние чистит
  `onPaletteDragEnd`.

Touch-путь (release создаёт блок в точке пальца, cancel прерывает),
placement mode, long-press, мобильные листы и CSS не тронуты. Шаблоны и
CSS не менялись — синхронность `editor.html`/`index.html` сохранена.

Не выполнено в песочнице: фактический прогон e2e (нет запускаемого браузера;
сеть к localhost закрыта). Тест собран (`--collect-only`) и написан по
контракту готовности из `test_touch.py`.

# Замечания

- Любые будущие глобальные `pointercancel`-обработчики должны различать
  «жест прерван браузером» (touch) и «жест конвертирован в HTML5 DnD»
  (mouse/pen над `draggable`) — это разные семантики одного события.
- `page.drag_to` в e2e не покрывает реальный мышиный DnD (не генерирует
  `pointercancel` и не проверяет координаты) — для DnD-регрессий использовать
  `page.mouse` + assert координат (`data-coords`).
