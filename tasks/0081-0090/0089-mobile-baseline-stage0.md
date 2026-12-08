# Суть проблемы

Мобильная адаптивность редактора не была зафиксирована: не было ни одного
e2e-теста на мобильном viewport, в CSS использовался `100vh` без фолбэка на
`100dvh` (в iOS Safari URL-бар перекрывает нижнюю часть холста), отсутствовали
`env(safe-area-inset-*)` (контент залезает под вырез/статус-бар на notch-устройствах),
а система брейкпоинтов сводилась к единственному `@media (max-width: 800px)`
в редакторе и `@media (max-width: 768px)` на страницах. В CI e2e вообще не
запускались (`publish.yml` — только `pytest tests/ --ignore=tests/e2e`).

Без зафиксированного baseline последующие этапы роадмапа #2 (touch-ввод,
компоновка, зум — задачи #4–#7) не на что опереться и легко регрессируют.

Аудит (issue #3, HEAD `c869e25`):
- `tests/e2e/` — 0 упоминаний `viewport`/`device`/`is_mobile`/`has_touch`/`orientation`;
- `100vh` без `dvh`: `editor.css:3`, `style.css:23`, `editor.css:677`; `dvh` — нигде;
- `env(safe-area-inset-*)` — отсутствует;
- брейкпоинтов нет: только `editor.css:937` `@media (max-width: 800px)` и
  `style.css:278` `@media (max-width: 768px)`;
- частично выполнено: `viewport` meta корректна (без `user-scalable=no`) во
  всех entry-точках.

# Задача

Этап 0 (baseline) из роадмапа #2 (issue #3). Зафиксировать мобильный baseline,
**не трогая** логику touch-ввода/компоновки/зума (это этапы #4–#7):

1. e2e-smoke на мобильных viewport (Playwright, iPhone 13 + Pixel 7,
   portrait + landscape) для `/`, `/project/{id}`, `/layout/{id}` и
   static-режима: загрузка без ошибок, отсутствие горизонтального
   переполнения, кликабельность ключевых кнопок.
2. `100vh` → `100dvh` с фолбэком (пара объявлений) в `editor.css` (root,
   props-modal) и `style.css` (body).
3. `env(safe-area-inset-*)` для хедеров; `viewport-fit=cover` в meta viewport.
4. Брейкпоинт-система `xs ≤480 / sm ≤767 / md 768–1023 / lg ≥1024` вместо
   единственного `800px`, оформленная как соглашение (этапы #4–#7 опираются).
5. (по возможности) job с мобильными e2e в CI.

Критерии приёмки (из #2):
- e2e-тесты на мобильных viewport проходят в CI;
- нет горизонтального переполнения на iPhone SE / Pixel 7 в portrait и landscape;
- холст и хедер не обрезаются URL-баром iOS Safari (переход на `100dvh`).

# План работ

- [x] e2e: мобильные профили (iPhone 13, Pixel 7 × portrait/landscape) — фикстуры
      `mobile_profile`/`mobile_page` в `tests/e2e/conftest.py`
- [x] e2e: `tests/e2e/test_mobile.py` — smoke для `/`, `/project/{id}`,
      `/layout/{id}`, static-режима (без ошибок, без horiz. переполнения,
      кликабельность кнопок, корректная viewport-meta)
- [x] CSS: `100vh`→`100dvh` с фолбэком — `editor.css` (`.editor-root`,
      `.props-modal__dialog`), `style.css` (`body`), inline в redirect-страницах
- [x] CSS: `env(safe-area-inset-*)` в `.editor-header` и `.header`;
      `viewport-fit=cover` во всех entry-точках
- [x] CSS: брейкпоинт-система xs/sm/md/lg (соглашение в начале `editor.css`);
      `@media (max-width: 800px)` → `sm (≤767)`; планшет 768+ — десктоп-раскладка
- [x] Python-тесты `tests/test_css_baseline.py` — фиксируют baseline текстом
      CSS/HTML (проходят без браузера, в основном CI)
- [~] CI: job e2e (desktop + mobile) на PR/push в develop — **подготовлен**, но
      **не закоммичен**: push `.github/workflows/*` отклоняётся GitHub-политикой
      (Personal Access Token без scope `workflow`). Файл приложен к MR для ручного
      добавления мейнтейнером (см. «Выполнение задачи» / «Замечания»).
- [x] dev-зависимости: `pytest-playwright`, `requests` в `pyproject.toml`
- [x] Прогнать существующие тесты (unit/API + JS) и новые

# Исследование

- **Playwright device-дескрипторы.** `playwright.devices["iPhone 13"]` /
  `["Pixel 7"]` дают viewport/DPR/`is_mobile`/`has_touch`/UA. Landscape —
  тот же дескриптор с переставленными width/height: Chromium выводит CSS-фичу
  `orientation` из соотношения сторон viewport, поэтому перестановки достаточно
  для срабатывания `@media (orientation: landscape)`.
- **pytest-playwright фикстуры.** `page` (session-scoped browser + fresh
  context) уже даёт `browser`/`playwright`. Для мобильных профилей — свой
  `mobile_page` поверх session-scoped `browser` (fresh context → localStorage
  static-режима не протекает между тестами). Из дескриптора в `new_context()`
  нельзя передавать `default_browser_type` (это метаданные) — вырезается.
- **autouse `reset_page_state`** тянул фикстуру `page` (desktop) даже в
  мобильных тестах → открывался второй, неиспользуемый контекст. Исправлено:
  фикстура проверяет `"page" in request.fixturenames` и пропускает сброс для
  тестов со своим `mobile_page`.
- **dvh-фолбэк.** Пара `height: 100vh; height: 100dvh;` — где понятны обе,
  выигрывает вторая; где `dvh` не поддерживается — остаётся `vh`. Аналогично
  для `min-height`/`max-height: calc(...)`.
- **safe-area + переменные.** Media-запросы, меняющие `padding` целиком, затёрли
  бы `env()`-надбавку. Решение: базовые отступы вынесены в CSS custom properties
  (`--header-pad-*`, `--page-header-pad-*`, `--container-pad-*`), media-запросы
  меняют только значения переменных, а `padding` объявлен один раз через `calc()`
  с `env(safe-area-inset-*)`.
- **Песочница агента.** Chromium/Chrome не запускается (firejail → SIGTRAP), а
  curl к `127.0.0.1` запрещён allowlist — e2e локально не исполняются. Поэтому
  поведенческие проверки вынесены в CI-job (`e2e.yml`), а в основной
  `pytest tests/ --ignore=tests/e2e` добавлен `tests/test_css_baseline.py` —
  текстовая фиксация baseline, не требующая браузера.

# Выполнение задачи

**e2e (`tests/e2e/`)**
- `conftest.py`: `MOBILE_PROFILES` (iphone13/pixel7 × portrait/landscape),
  фикстуры `mobile_profile` (parametrized) и `mobile_page` (Chromium + дескриптор
  устройства, landscape = swap viewport). `reset_page_state`/`cleanup_db`
  скорректированы, чтобы не тять desktop-`page` в мобильных тестах.
- `test_mobile.py`: 5 сценариев × 4 профиля = 20 тестов. Хелперы:
  `_assert_no_horizontal_overflow` (scrollWidth ≤ innerWidth+1),
  `_assert_clickable` (visible+enabled+в viewport после scroll_into_view),
  `_assert_viewport_meta` (device-width, без user-scalable=no, viewport-fit=cover),
  `_watch_errors` (pageerror + console.error). Данные — через API с префиксом
  `E2E: ` (чистит autouse `cleanup_db`).

**CSS**
- `editor.css`: `.editor-root` и `.props-modal__dialog` — пары vh/dvh;
  `.editor-header` — padding через `calc(... + env(safe-area-inset-*))`;
  responsive-секция переписана на sm/md/xs + `@media (orientation: landscape)`;
  в начале — комментарий-соглашение о брейкпоинтах.
- `style.css`: `body` — min-height vh/dvh; `.header` — safe-area + `flex-wrap`
  (перенос кнопок навигации вместо горизонтального распирания); `--*-pad-*`
  переменные; responsive-секция на xs/sm/md.
- entry-точки: `viewport-fit=cover` добавлен в `base.html`, `static/editor/index.html`,
  `static/index.html`, корневой `index.html`; в двух redirect-страницах inline
  `height:100vh` дополнен `100dvh`.

**Тесты**
- `tests/test_css_baseline.py` (12 тестов): пары vh/dvh + «нет голого 100vh без
  dvh-фолбэка», safe-area в обоих хедерах, отсутствие `max-width:800px`,
  наличие 480/767/768–1023, stack сайдбара под sm, наличие landscape-запроса,
  viewport-meta во всех entry-точках, dvh-пара в redirect-страницах.
- Прогон: `pytest tests/ --ignore=tests/e2e` → **450 passed** (включая 12 новых);
  `node --test tests/js/*.js` → **476 passed**; `pytest tests/e2e/ --collect-only`
  → 137 собрано (в т.ч. 20 мобильных). Реальный прогон e2e — в CI (в песочнице
  браузера нет).

**CI**
- Подготовлен `.github/workflows/e2e.yml`: push/PR в develop + workflow_dispatch;
  ставит `.[dev]`, `playwright install --with-deps chromium`, поднимает uvicorn с
  health-check, `pytest tests/e2e/ -v` (desktop + mobile), лог сервера при падении.
  **Закоммитить его не удалось**: `git push` отклоняется GitHub-политикой —
  Personal Access Token без scope `workflow` не имеет права создавать/менять файлы
  в `.github/workflows/` (`remote rejected: refusing to allow a Personal Access
  Token to create or update workflow ... without 'workflow' scope`). Это жёсткий
  серверный гейт, обходить который нельзя. Файл приложен к MR отдельным блоком —
  мейнтейнер с правами добавляет его вручную (или выдаёт агенту токен со scope
  `workflow`). Без него критерий «e2e на мобильных viewport проходят в CI»
  формально не закрыт; сами тесты и фикстуры в MR — да.

Не получилось исполнить локально: прогон e2e в браузере (Chrome в песочнице падает
из-за firejail → SIGTRAP, а curl к `127.0.0.1` закрыт allowlist). Проверено
косвенно: сбор тестов (137 e2e, из них 20 мобильных), CSS-baseline тесты,
статическая валидность селекторов по шаблонам.

# Замечания

- **Брейкпоинты — соглашение, не CSS-переменные.** Внутри `@media` custom
  properties недоступны, поэтому диапазоны зафиксированы комментарием в начале
  `editor.css` и зеркалятся в `@media`-блоках `editor.css`/`style.css`. Этапам
  #4–#7 добавлять мобильные правила только в xs/sm/md, ad-hoc ширины не вводить.
- **Порог 768→767**: ширина ровно 768 (iPad portrait) теперь попадает в md
  (десктоп-раскладка), а не в телефонный stack — намеренное сужение sm. Если на
  этапах #4–#7 потребуется иная граница — менять в одном месте (соглашение) и
  синхронно в `test_css_baseline.py`.
- **`viewport-fit=cover` включает safe-area inset'ы**, но сам по себе ничего не
  рисует — они нужны в `padding` хедеров. Без cover `env()` всегда 0.
- **e2e vs unit**: поведенческие мобильные проверки живут только в e2e (нужен
  браузер+сервер). Чтобы baseline не «протухал» в основном CI, дублируем его
  текстовыми инвариантами в `tests/test_css_baseline.py` (`pytest tests/`).
- **pytest-playwright** теперь обязательная dev-зависимость (иначе `tests/e2e/`
  не собираются); `requests` перенесён из `requirements.txt`-зависимости в `[dev]`.
- **Chrome в песочнице агента** не запускается (firejail SIGTRAP) и localhost
  закрыт allowlist — мобильные e2e нельзя проверить до MR; полагаться на job
  `e2e.yml`. При отладке локально — запускать на машине с рабочим Chromium.
- **GitHub workflow scope**: агентский PAT не может коммитить в `.github/workflows/`
  (push отклоняется на сервере). Любой будущий CI-workflow требует либо ручного
  добавления мейнтейнером, либо токена со scope `workflow`. На это стоит
  закладывать время при планировании задач с CI-изменениями.
- **z-порядок/компоновка холста не трогались** — только viewport-units,
  safe-area и media-запросы. Регрессий рендерера нет (parity/JS тесты зелёные).
