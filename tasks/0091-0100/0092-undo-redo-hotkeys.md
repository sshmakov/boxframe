# Суть проблемы

Задача: Undo/Redo по горячим клавишам — Ctrl+Z (Cmd+Z на macOS) — отменить,
Ctrl+Shift+Z (и Ctrl+Y как альтернатива) — повторить; в текстовом контексте
клавиши должны оставаться нативным браузерным undo/redo текста.

Ревизия `develop` (7f129f6) показала, что **модель истории уже есть и
переиспользуется, а не заводится заново**: `core/history.js`
(`withHistory(store)`) — snapshot-стеки поверх общего стора (web/`FetchStore`
и static/`LocalStorageStore`), хоткеи уже были подключены в `_bindKeys()`
(`editor.js`), кнопки `.undo-btn`/`.redo-btn` уже были привязаны к
`undoCount`/`redoCount` из колбэка `onChange`. Задача 0027 закрыла ядро.

Оставались четыре пробела против требований:

1. **Хрупкий критерий текстового контекста.** `inField` вычислялся только по
   `e.target` и только по тегу (`INPUT`/`TEXTAREA`/`SELECT`). Синтетический
   keydown, у которого target — не поле (часть движков стреляет на
   документ/обёртку), а каретка стоит в поле, проходил как «не поле» и
   откатывал документ вместо нативного undo текста. `document.activeElement`
   не учитывался.

2. **Раскладка/регистр.** Разбор шёл по `e.key.toLowerCase()`. Кириллическая
   раскладка отдаёт на клавише Z символ `я` — хоткей переставал работать.
   `event.code` (физическая клавиша) не использовался.

3. **Перехват чужих комбинаций.** Любая комбинация с Ctrl/Cmd разбиралась
   целиком, включая Alt-модификации (Alt+Ctrl+Z), которые принадлежат
   браузеру/ОС.

4. **Неполный набор тестов.** Были тесты кнопки Undo и одного нажатия
   Ctrl+Shift+Z (`test_web_editor_undo_redo`, `test_static_editor_undo_redo`).
   Не было: (а) серии undo/redo подряд с проверкой согласованности и
   затирания redo-стека новой правкой, (б) теста «Ctrl+Z **внутри** поля =
   нативный undo, документ не откатывается», (в) юнит-тестов самой логики
   решения о хоткее (раскладка, модификаторы, типы полей).

# Задача

Довести существующий хоткей-механизм до требований, не заводя параллельную
историю:

- корректный type-aware критерий текстового контекста (тег + `type` у
  `<input>` + `contenteditable` + `document.activeElement`);
- раскладка/регистр через `event.code` с фолбэком на `event.key`, без
  deprecated `keyCode`;
- не перехватывать комбинации с Alt;
- кнопки тулбара остаются в синхроне сhistory (уже есть — зафиксировать
  тестом, включая случай «стек восстановлен после reload»);
- тесты: юнит (чистые хелперы решения) + e2e desktop и static по всем трём
  критериям приёмки.

# План работ

- [x] Ревизия: `core/history.js`, `_bindKeys()`, кнопки в обеих entry-точках,
  существующие тесты (0027/0028)
- [x] Вынести решение о хоткее в чистые функции (`undoRedoAction`,
  `isTextEditingElement`, `isTextEditingContext`) — тестируемые в Node без DOM
- [x] Перевести `_bindKeys()` на эти функции; существующие хоткеи (Ctrl+D,
  Delete/Backspace, Escape, стрелки) не трогать
- [x] Юнит-тесты `tests/js/test_editor_keys.js` (включая интеграционный тест
  обработчика на fake-document)
- [x] E2E: серия undo/redo (web + static), Ctrl+Z в inline-редакторе и в поле
  панели свойств = нативный undo (web + static), синхрон кнопок после reload
- [x] Прогнать unit + css_baseline + JS + e2e desktop/mobile

# Исследование

**Где живёт история.** `withHistory(store, options)` оборачивает стор и
обёртывает мутации (`createBlock`/`updateBlock`/`deleteBlock`/`batchBlocks`/
`clear`/`replaceState`): перед мутацией — снапшот полного состояния
(`{width, height, blocks}`) в `undoStack`, `redoStack` очищается. Откат —
`replaceState` (local) / батч `PUT /blocks` (web). Coalescing: consecutive
`update:<blockId>` в окне 500 мс = одна запись. Стеки персистентны
(localStorage, `boxframe.history.layout.<id>` в web-режиме) и валидируются
при загрузке против состояния — при расхождении сбрасываются.

**Ключевой вывод для тестов:** история и кнопки уже связаны через `onChange`
→ `undoCount`/`redoCount` → `:disabled`. Значит требованию 4 соответствовало
и нужно было только добавить проверки, а не менять код кнопок.

**Нативный undo в Chromium (проверено зондом).** `keyboard.type()` в
`<textarea>`/`<input type=text>` действительно записывается в undo-стек поля:
`Control+z` → `'alpha beta'` → `'alpha'`, `Control+Shift+z` → обратно. Но
Chromium группирует («склеивает») набранный текст в undo-шаги, поэтому в
e2e корректно утверждать «значение изменилось», а не «значение стало ровно
предыдущим» — иначе тест flaky по гранулярности шагов браузера.

**Типы `<input>`.** В редакторе поля панели свойств: `type=number` (Geometry),
`type=text` (single-line text), `<textarea>` (Content в модалке), `<select>`
(Text align), кнопки `type=button` (segmented/charpicker); в модалке импорта
ASCII — `<textarea>` + `type=radio`. В текстовый контекст включены текстовые
типы (`text, search, url, tel, email, password, number, date,
datetime-local, time, month, week, color`) и `<select>`; `radio/checkbox/
button/submit/reset/file/range` — нет: у них нет нативного undo текста, и
прежний код покрывал их «за компанию» по тегу. Осознанное сужение: с
фокусом на radio/checkbox хоткей теперь работает (раньше — молча
проглатывался).

# Выполнение задачи

**`boxframe/static/js/editor.js`**

- новые чистые функции (экспортированы для Node-тестов):
  - `TEXT_INPUT_TYPES` + `isTextEditingElement(el)` — тег + `getAttribute
    ("type")` (у `<input>` без атрибута type дефолт `text`) +
    `isContentEditable`;
  - `isTextEditingContext(target, doc)` — target **или** `doc.activeElement`;
  - `undoRedoAction(event)` — `Ctrl/Cmd + Z` → `undo`,
    `Ctrl/Cmd + Shift + Z` → `redo`, `Ctrl/Cmd + Y` → `redo`; иначе `null`.
    Сначала `event.code` (`KeyZ`/`KeyY`), фолбэк на `event.key` если `code`
    нет; `altKey` → `null`; `keyCode` не используется.
- `_bindKeys()` — **два guard-а намеренно**:
  - `inTextField = isTextEditingContext(e.target, document)` — только для
    Undo/Redo. Именно этот контекст имеет нативный браузерный undo текста,
    которому надо уступить. Побочный плюс: хоткей работает и когда фокус на
    кнопке тулбара или на radio/checkbox (у них нативного undo текста нет);
  - `inField = isFormControlTarget(e.target)` — прежний tag-based guard для
    Ctrl+D / Delete / Escape / стрелок. Сужение до текстовых типов изменило
    бы их поведение (radio/checkbox в модалке ASCII-импорта), поэтому он
    сохранён как был.
  Ветка Ctrl/Cmd guarded на `!e.altKey`; разбор через `undoRedoAction`;
  Ctrl+Y — явный alias redo. Ветки Escape / Delete / Backspace / стрелки не
  менялись.

**Тесты**

- `tests/js/test_editor_keys.js` (новый, 32 теста): маппинг клавиш (Ctrl/Cmd,
  Shift, Y, фолбэк без `code`), кириллическая раскладка (`code: "KeyZ"`,
  `key: "я"`), игнор Alt и «не наши» комбинации, типы полей (все текстовые
  типы, `<input>` без type, textarea/select/contenteditable, не-текстовые
  типы), `activeElement`, и интеграция `_bindKeys()` на fake-document:
  undo/redo вызываются, в поле — нет и `preventDefault` не ставится, с
  фокусом на кнопке тулбара — работают, существующие хоткеи живы.
- `tests/e2e/test_editor.py` (+6 тестов):
  - `test_web_editor_undo_redo_hotkey_series` — три правки, три undo по
    хоткею, кнопка Undo как шаг стека, redo через Ctrl+Y и Ctrl+Shift+Z,
    новая правка после undo затирает redo-стек; кнопки синхронны на каждом
    шаге;
  - `test_web_editor_undo_in_text_field_is_native` — Ctrl+Z в inline
    `<textarea>` откатывает текст поля, блок и стеки не тронуты (Undo остаётся
    disabled), редактор открыт;
  - `test_web_editor_undo_in_props_field_is_native` — то же в `<textarea>`
    модалки всех свойств;
  - `test_static_editor_undo_redo_hotkey_series` — серия в static-режиме;
  - `test_static_editor_undo_buttons_sync_after_reload` — кнопки отражают
    восстановленный из localStorage стек;
  - `test_static_editor_undo_in_text_field_is_native` — нативный undo в
    static-режиме.

**Не получилось / не менялось:** параллельная история не вводилась — её нет и
не нужно; формат псевдографики и API не тронуты; `core/history.js` не менялся
(модель удовлетворяет требованиям, правки только в слое клавиш).

# Замечания

- Любые новые хоткеи в `_bindKeys()` должны разбираться по `event.code`
  (фолбэк на `key`), а не по `keyCode`/одному `key`: иначе они ломаются на
  не-латинской раскладке.
- Текстовый guard — один на все хоткеи (`isTextEditingContext`), включая
  проверку `document.activeElement`: target может быть не полем.
- В e2e, проверяющих нативный undo поля, не утверждать точную гранулярность
  отката Chromium (набор символов склеивается в один шаг) — утверждать
  «изменилось» + «документ не откатился».
- `tests/e2e/test_projects.py::test_delete_layout_button_removes_card`
  **падает на чистом develop (7f129f6)** — HTMX-удаление карточки layout не
  убирает её из DOM; к хоткеям отношения не имеет, заведено отдельно.
- `test_props_modal_esc_closes_modal_then_selection` — flaky (drag/timing),
  при повторном прогоне проходит (4/4).
