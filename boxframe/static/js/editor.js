/**
 * Editor app: manages block state, rendering, and export.
 */

/**
 * Undo/Redo hotkeys — the decision helpers (pure, unit-testable in Node).
 *
 * The global keydown handler must hand Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y over
 * to the browser's native text undo while the user is editing text: a
 * focused <input> of a text-like type, a <textarea>, a <select> or any
 * contenteditable element (the properties panel fields, the inline canvas
 * editor, rename/search inputs). In those contexts Ctrl+Z must revert the
 * field's own text, never the layout document.
 *
 * <select> is treated as an editing context too: it is a focused form
 * control the user is operating on, and hijacking it would silently change
 * the document while the control still shows the old value.
 */
var TEXT_INPUT_TYPES = [
    "", "text", "search", "url", "tel", "email", "password", "number",
    "date", "datetime-local", "time", "month", "week", "color",
];

/**
 * True when `el` is a control whose text the browser undoes natively.
 * Checks the tag, the `type` attribute of <input> (a <input> without a
 * type attribute defaults to "text") and the contenteditable flag.
 */
function isTextEditingElement(el) {
    if (!el || !el.tagName) return false;
    var tag = String(el.tagName).toUpperCase();
    if (tag === "TEXTAREA" || tag === "SELECT") return true;
    if (el.isContentEditable) return true;
    if (tag === "INPUT") {
        var type = (el.getAttribute && el.getAttribute("type") || "text").toLowerCase();
        return TEXT_INPUT_TYPES.indexOf(type) !== -1;
    }
    return false;
}

/**
 * True when the keyboard focus is in a text-editing context. Both the
 * event target and document.activeElement are consulted: the target can be
 * a non-focusable element (or the body) while the caret sits in a field.
 */
function isTextEditingContext(target, doc) {
    if (isTextEditingElement(target)) return true;
    var active = doc && doc.activeElement;
    return active !== target && isTextEditingElement(active);
}

/**
 * True when the event target is ANY form control (by tag, regardless of the
 * input type) or a contenteditable element. This is the guard the non-history
 * shortcuts (Escape / Delete / arrows) have always used; it is kept as-is so
 * their behaviour does not shift — narrowing it to text types would let
 * Delete/Escape act while a radio or checkbox in a modal holds focus.
 */
function isFormControlTarget(target) {
    if (!target || !target.tagName) return false;
    var tag = String(target.tagName).toUpperCase();
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" ||
        !!target.isContentEditable;
}

/**
 * Map a keydown event to an editor history action: "undo" | "redo" | null.
 *
 *   Ctrl/Cmd + Z            → undo
 *   Ctrl/Cmd + Shift + Z    → redo
 *   Ctrl/Cmd + Y            → redo (alternative binding)
 *
 * Layout-independent: `event.code` (the physical key, "KeyZ"/"KeyY") is
 * checked first, `event.key` is the fallback for engines without `code`.
 * A Cyrillic layout reports key "я" on the Z key, so `code` is what keeps
 * the hotkey working across layouts. `keyCode` is deliberately unused
 * (deprecated). Any combination carrying Alt is left alone — those belong
 * to the browser/OS, and the editor must not steal them.
 */
function undoRedoAction(event) {
    if (!event) return null;
    if (!event.ctrlKey && !event.metaKey) return null;
    if (event.altKey) return null;

    var code = event.code || "";
    var key = String(event.key || "").toLowerCase();
    var isZ = code === "KeyZ" || (!code && key === "z");
    var isY = code === "KeyY" || (!code && key === "y");

    if (isZ) return event.shiftKey ? "redo" : "undo";
    if (isY) return "redo";
    return null;
}

/**
 * Decide what a mobile tab press does: which sheet becomes active and
 * whether the all-properties modal must be dismissed first.
 *
 * The tab strip is the always-visible handle of the bottom sheets, and the
 * all-properties modal is positioned ABOVE it (the portrait block in
 * editor.css reserves --mobile-tabbar-h), so the strip stays visible and
 * tappable while the modal is open. A tab press therefore reaches the strip
 * and must close the modal — otherwise the modal (z-index 300) would sit on
 * top of the sheet the tab just opened. The tab itself always selects a
 * sheet: pressing the active tab collapses it (toggle), any other tab
 * activates it.
 *
 * Pure function (no editor state) — unit-testable in Node.
 *
 * @returns {{sheet: string|null, closeModal: boolean}}
 */
function sheetSwitchPlan(currentSheet, pressedSheet, modalOpen) {
    return {
        sheet: currentSheet === pressedSheet ? null : pressedSheet,
        closeModal: !!modalOpen,
    };
}

/**
 * Render the selection — every selected block with all of its descendants —
 * into a standalone pseudo-graphic string anchored at (0,0) (the top-left of
 * the selection's bounding box), so the text can be pasted anywhere.
 *
 * A selected block whose parent is also selected keeps its relative
 * coordinates and parent link (the hierarchy is preserved). A selected
 * block whose parent is NOT selected becomes a root of the result: its
 * coordinates are converted to absolute (canvas) coordinates and shifted
 * so the selection's top-left corner lands at (0,0).
 *
 * Pure function (no editor state) — unit-testable in Node.
 */
function selectionToAscii(blocks, selectedIds) {
    if (!blocks || !selectedIds || !selectedIds.length) return "";

    var byId = {};
    blocks.forEach(function (b) { byId[b.id] = b; });

    // Union of the subtrees of every selected block (a selected child of a
    // selected parent is already covered by the parent's subtree).
    var idSet = {};
    selectedIds.forEach(function (id) {
        if (!byId[id]) return;
        var queue = [id];
        while (queue.length) {
            var cur = queue.shift();
            if (idSet[cur]) continue;
            idSet[cur] = true;
            blocks.forEach(function (b) {
                if (b.parent_id === cur) queue.push(b.id);
            });
        }
    });

    var members = blocks.filter(function (b) { return idSet[b.id]; });
    if (!members.length) return "";

    // Absolute (canvas) position — walks up the parent chain, adding the
    // 1-cell container padding at each level.
    function absPos(b) {
        var x = b.x, y = b.y, pid = b.parent_id;
        while (pid && byId[pid]) {
            var p = byId[pid];
            x = p.x + 1 + x;
            y = p.y + 1 + y;
            pid = p.parent_id;
        }
        return { x: x, y: y };
    }

    var minX = Infinity, minY = Infinity;
    members.forEach(function (b) {
        var p = absPos(b);
        if (p.x < minX) minX = p.x;
        if (p.y < minY) minY = p.y;
    });

    var out = members.map(function (b) {
        if (b.parent_id && idSet[b.parent_id]) {
            return Object.assign({}, b); // hierarchy preserved
        }
        var p = absPos(b);
        return Object.assign({}, b, {
            x: p.x - minX,
            y: p.y - minY,
            parent_id: null,
        });
    });

    return PGRenderer.render(out, null, null);
}

/**
 * Build the copies for duplicating a selection: every selected block is
 * copied with its whole subtree. A selected block that is a descendant of
 * another selected block is already covered by the ancestor's subtree and
 * is not copied twice.
 *
 * The root of each copied tree gets a one-cell offset (clamped at the
 * canvas origin for top-level blocks); descendants keep their relative
 * coordinates and are re-parented to the copy of their original parent.
 *
 * Pure function (no editor state) — unit-testable in Node.
 * nextId() — client-side id generator for the copies.
 * baseOrder — copies get orders baseOrder+1, baseOrder+2, ... (pass
 * MAX(order) so the copies land above every existing block).
 */
function buildDuplicates(blocks, selectedIds, nextId, baseOrder) {
    if (!blocks || !selectedIds || !selectedIds.length) return [];

    var byId = {};
    blocks.forEach(function (b) { byId[b.id] = b; });

    // Roots of the copied trees: selected blocks that are not a
    // descendant of another selected block.
    var roots = selectedIds.filter(function (id) {
        if (!byId[id]) return false;
        return !selectedIds.some(function (other) {
            if (other === id) return false;
            var pid = byId[id].parent_id;
            while (pid && byId[pid]) {
                if (pid === other) return true;
                pid = byId[pid].parent_id;
            }
            return false;
        });
    });

    var idMap = {}; // original id → copy id
    var copies = [];
    var nextOrder = (baseOrder || 0) + 1;
    roots.forEach(function (rootId) {
        // BFS: parents before children, so idMap is ready for descendants
        var queue = [rootId];
        while (queue.length) {
            var id = queue.shift();
            var src = byId[id];
            if (!src) continue;
            var isRoot = id === rootId;
            var copy = {
                id: nextId(),
                block_type: src.block_type,
                x: isRoot ? (src.parent_id ? src.x + 1 : Math.max(0, src.x + 1)) : src.x,
                y: isRoot ? (src.parent_id ? src.y + 1 : Math.max(0, src.y + 1)) : src.y,
                width: src.width,
                height: src.height,
                content: src.content,
                border_style: src.border_style,
                parent_id: isRoot ? src.parent_id : (idMap[src.parent_id] || null),
                meta: src.meta || {},
                order: nextOrder++,
            };
            idMap[id] = copy.id;
            copies.push(copy);
            blocks.forEach(function (b) {
                if (b.parent_id === id) queue.push(b.id);
            });
        }
    });
    return copies;
}

function editorApp() {
    return {
        layoutId: null,
        blocks: [],
        _seqCounter: 0,    // monotonic document-order stamp (z-order tie-break)
        blockTypes: [],
        borderStyles: [],
        rawText: '',
        htmlPreview: '',
        loading: true,
        // Layout dimensions (visual bounds line). Tracked so an import in
        // "add" mode can keep the current bounds instead of the file's.
        layoutWidth: null,
        layoutHeight: null,

        // ── Undo/redo (kept in sync by the history store's onChange) ──
        undoCount: 0,
        redoCount: 0,

        // ── ASCII import state ──────────────────────────────────
        asciiImportOpen: false,
        asciiInput: '',
        asciiMode: 'replace',

        // ── Inline content editing state ────────────────────
        editingBlock: null,    // block being edited (null = editor closed)
        editText: '',          // textarea content while editing

        // ── Selection state ─────────────────────────────────────
        // Multi-selection: the list of selected block ids. The first id is
        // the "primary" block — the properties panel anchors to it and its
        // values seed the panel inputs.
        selectedIds: [],
        pendingBlock: null,    // block under cursor on mousedown (click vs drag)
        pendingToggle: false,  // shift/ctrl+click on a block → toggle on mouseup

        // Hover highlight driven by the elements tree: hovering a row
        // outlines the matching block on the canvas (informational, no click).
        // On touch there is no hover — a tap on a row highlights the block
        // for a moment instead (issue #4), then this timer clears it.
        hoveredBlockId: null,
        hoverClearTimer: null,

        // ── Marquee (rubber-band) selection state ──────────────
        marquee: null,         // { startX, startY, curX, curY, add } in content px
        marqueeEl: null,

        // ── Properties panel (generated from the schema) ───────
        // The panel body markup — generated once from the declarative
        // schema (core/properties.js); the reactivity lives in the
        // panelSections getter and the bindings inside the markup.
        // Sections are always open (no collapse state).
        propsPanelHTML: '',
        // The all-properties modal (task 0054): the same schema-generated
        // markup, all sections (primary + secondary), opened from the
        // panel's Properties button. showPropsModal is the user intent —
        // the visibility is `showPropsModal && selectedBlock &&
        // !editingBlock`, and the flag resets itself when the selection
        // is cleared (x-effect on the modal root).
        propsModalHTML: '',
        showPropsModal: false,
        // Modal drag position (by the header): null until the first drag
        // (the dialog is flex-centered), then absolute left/top. Kept for
        // the session (close/reopen keeps the spot), resets on reload.
        modalPos: null,
        modalDrag: null,

        // ── Pointer input (Этап 1 — touch, issue #4) ────────────────
        // Every canvas interaction runs on Pointer Events (pointerdown/
        // pointermove/pointerup) so mouse, touch and pen share one code
        // path. The active gesture's pointer type drives the drag
        // threshold (touch needs a larger one — a finger wobbles) and
        // the long-press timers (touch has no modifier keys and no
        // hover).
        pointerType: 'mouse',    // pointerType of the active gesture
        longPressTimer: null,    // pending long-press (multi-select / placement)
        lastTapBlockId: null,    // touch double-tap → inline edit (bonus)
        lastTapAt: 0,
        // Placement mode (touch palette flow): a type picked in the
        // palette (long-press on the button) is armed; the next tap on
        // the canvas creates the block there. HTML5 drag-and-drop stays
        // for the mouse.
        placementType: null,
        longPressFired: false,   // the long-press already acted for this press
        // A touch tap on a palette button was already resolved by the
        // pointer handlers; the synthesized click that follows must not
        // add a second block.
        paletteTapHandled: false,
        // A palette button pressed by touch, not yet resolved into a tap,
        // a long-press (placement mode) or a palette drag.
        palettePending: null,

        // ── Drag state ──────────────────────────────────────────
        dragMode: null,          // 'palette' | 'pending' | 'move' | 'resize' | 'marquee' | null
        dragType: null,          // block type string (palette drag)
        dragBlock: null,         // block object (move / resize drag)
        dragGroup: false,        // move drag of a whole multi-selection
        dragSelection: false,    // mousedown inside an active selection → drag it
        dragGroupOriginal: null, // [{id, x, y}] of the selected blocks at drag start
        dragGroupAnchor: null,   // absolute rect of the dragged block at drag start
        dragGroupDx: 0,          // committed group delta (grid cells)
        dragGroupDy: 0,
        dragStartX: 0,
        dragStartY: 0,
        dragOffsetX: 0,
        dragOffsetY: 0,
        dragGridX: -1,
        dragGridY: -1,

        // ── Resize state ───────────────────────────────────────
        resizeStartW: 0,         // block (or group bbox) width at resize start
        resizeStartH: 0,         // block (or group bbox) height at resize start
        resizeStartX: 0,         // block (or group bbox) X at resize start
        resizeStartY: 0,         // block (or group bbox) Y at resize start
        resizeStartClientX: 0,   // mouse X at resize start (client coords)
        resizeStartClientY: 0,   // mouse Y at resize start (client coords)
        resizePreviewW: 0,       // preview width during drag (grid cells)
        resizePreviewH: 0,       // preview height during drag (grid cells)
        resizeGroup: false,      // resize drag of a whole multi-selection
        resizeOriginal: null,    // [{id, x, y, width, height}] of the selected blocks
        resizePreviewX: 0,       // preview origin (grid cells)
        resizePreviewY: 0,
        resizeCorner: 'se',      // dragged corner: 'nw' | 'ne' | 'sw' | 'se'

        // ── Grid partition drag state (0067) ───────────────────
        gridDrag: null,         // {axis, index, blockId, widths, ...} while a
                                // grid partition handle is dragged

        previewEl: null,
        dropTargetIds: [],    // box ids highlighted as the drop parent during a drag
        charWidth: 0,
        charHeight: 0,

        // ── Mobile layout state (Этап 2, issue #5) ────────────
        // Which bottom sheet is open on a phone: 'palette' | 'elements' |
        // 'props' | null (collapsed — tab strip only). The palette/elements
        // sheets are the same sidebar sheet (both sections, scrolled to the
        // requested one); 'props' replaces it with the properties sheet.
        // On md/lg the sidebar always shows both sections and this state is
        // inert (the CSS gates it by media query). Default: open, so the
        // palette is reachable without an extra tap (issue #4 behaviour).
        mobileSheet: 'palette',
        // Keyboard height in CSS px (from visualViewport; 0 when closed).
        // Mirrored into the --kb-inset custom property so the fixed sheets
        // rise above the keyboard instead of hiding behind it.
        kbInset: 0,
        // Swipe-down-to-close on the modal header (narrow screens only):
        // the active gesture and its current downward offset.
        modalSwipe: null,
        modalSwipeDy: 0,

        async init() {
            // The properties panel body is generated once from the
            // declarative schema (core/properties.js) — the single source
            // of truth for both editors. The floating panel iterates the
            // primary sections; the all-properties modal — all of them.
            this.propsPanelHTML = PGProperties.buildPropsPanelHTML();
            this.propsModalHTML = PGProperties.buildPropsPanelHTML("modalSections");

            // Verify the Align SVG icons load (flips `align-icons-ok`;
            // the option text stays the fallback label until then)
            this._verifyAlignIcons();

            // Web mode: the server-rendered page sets data-layout-id → talk
            // to the API. Static mode (no layout id) → localStorage store
            // (the layout survives page reloads).
            const root = document.querySelector('[data-layout-id]');
            this.layoutId = root?.dataset.layoutId || null;
            // The undo/redo buffer also survives page reloads: the snapshot
            // stacks are persisted to localStorage (scoped per layout in
            // web mode, where several layouts share one browser).
            const historyOptions = {
                onChange: (counts) => {
                    this.undoCount = counts.undoCount;
                    this.redoCount = counts.redoCount;
                },
                storage: typeof localStorage !== "undefined" ? localStorage : null,
            };
            if (this.layoutId) {
                historyOptions.historyKey = "boxframe.history.layout." + this.layoutId;
            }
            this.store = withHistory(this.layoutId
                ? createFetchStore(this.layoutId, root.dataset.projectId)
                : createLocalStorageStore(), historyOptions);

            await Promise.all([
                this.fetchInfo(),
                this.fetchBlocks(),
                this.refreshRender()
            ]);

            // Measure char size AFTER Alpine.js has rendered the .ascii-art
            // layer, then re-render with exact pixel dimensions so overlays
            // align. The canvas uses the JetBrains Mono web-font (box-drawing
            // coverage on mobile); wait for it to load before the first
            // measurement so charWidth is taken from the real glyph metrics,
            // not a fallback that may differ on mobile (FOUT). document.fonts
            // is missing only in very old engines — then measure immediately.
            this.$nextTick(async () => {
                await this._waitForCanvasFont();
                this._measureCharSize();
                this.refreshRender();
            });

            this._bindGlobalPointerUp();
            this._bindGlobalPointerMove();
            this._bindFileDrop();
            this._bindKeyboardInset();
            this._bindKeys();
            // Defer binding until Alpine.js has updated the DOM via x-html
            this.$nextTick(() => this._bindResizeHandles());
            this.loading = false;
        },

        // ── Mobile layout (Этап 2, issue #5) ───────────────────

        // "Narrow" = the phone layout applies: a portrait phone (sm) or any
        // landscape device up to a small tablet (a landscape phone is wider
        // than sm — 844–915 CSS px — yet still needs overlay sheets). The
        // condition mirrors the CSS media queries of the mobile block.
        _isNarrow() {
            if (typeof window === "undefined" || !window.matchMedia) return false;
            return window.matchMedia("(max-width: 767px)").matches
                || window.matchMedia("(max-width: 1023px) and (orientation: landscape)").matches;
        },

        // Classes driving the bottom-sheet CSS (see the mobile block in
        // editor.css): exactly one of sheet-palette / sheet-elements /
        // sheet-props / sheet-none. The Properties sheet needs a selection;
        // without one it falls back to the sidebar sheet (clearing the
        // selection closes the props sheet automatically, without touching
        // the selection paths).
        get sheetClasses() {
            let sheet = this.mobileSheet;
            if (sheet === 'props' && !this.selectedBlock) sheet = 'palette';
            const cls = {};
            cls['sheet-' + (sheet || 'none')] = true;
            return cls;
        },

        // Tab press: open a sheet, or close it when its tab is pressed again.
        // With the all-properties modal open the tab strip is NOT covered by
        // it (the modal sits above the strip — see the portrait block in
        // editor.css), so a tab tap reaches the strip and must dismiss the
        // modal first: otherwise the modal (z 300) would sit on top of the
        // newly opened sheet. The tab always selects a sheet; the modal is a
        // transient overlay any tab tap closes.
        setMobileSheet(sheet) {
            const plan = sheetSwitchPlan(this.mobileSheet, sheet, this.showPropsModal);
            if (plan.closeModal) this.showPropsModal = false;
            this.mobileSheet = plan.sheet;
        },

        // A tap on empty canvas dismisses the palette/elements sheet (the
        // properties sheet is closed by clearing the selection) so a single
        // tap gives the canvas the whole viewport back.
        _closeCanvasSheets() {
            if (this.mobileSheet === 'palette' || this.mobileSheet === 'elements') {
                this.mobileSheet = null;
            }
        },

        // On a phone the properties sheet opens with the selection (the
        // floating panel has no place to float to) — the palette stays
        // reachable through the tab strip.
        _autoOpenPropsSheet() {
            if (this._isNarrow()) this.mobileSheet = 'props';
        },

        // ── On-screen keyboard (Этап 2, issue #5) ──────────────
        // The editor is a fixed-height app shell, so the keyboard shrinks
        // visualViewport without scrolling the document: the fixed sheets
        // would sit behind the keyboard. The visible gap is mirrored into
        // --kb-inset (the sheets' bottom offset) and focused fields inside
        // a sheet are scrolled into the remaining visible area.
        _bindKeyboardInset() {
            if (typeof window === "undefined" || typeof document === "undefined") return;

            const apply = () => {
                let inset = 0;
                if (window.visualViewport) {
                    const vv = window.visualViewport;
                    const gap = window.innerHeight - (vv.height + vv.offsetTop);
                    inset = Math.max(0, Math.round(gap));
                }
                this.kbInset = inset;
                document.documentElement.style.setProperty('--kb-inset', inset + 'px');
            };

            if (window.visualViewport) {
                window.visualViewport.addEventListener('resize', apply);
                window.visualViewport.addEventListener('scroll', apply);
            }
            window.addEventListener('resize', apply);

            // A focused field inside a sheet (or the inline canvas editor)
            // is scrolled to the centre of its scroller, which keeps it in
            // the zone left visible by the keyboard.
            document.addEventListener('focusin', (e) => {
                const t = e.target;
                if (!t || !t.matches || !t.matches('input, textarea, select')) return;
                apply();
                if (!this.kbInset) return;
                try {
                    t.scrollIntoView({ block: 'center', behavior: 'smooth' });
                } catch (err) { /* older browsers: no options object */ }
            });

            apply();
        },

        // ── Keyboard shortcuts ─────────────────────────────────

        // Global shortcuts. Skipped while a text field has focus so native
        // input editing keeps working (inline content editor, properties
        // panel inputs, rename/search fields) — except Escape: the open
        // all-properties modal closes first, even from its own fields:
        //   Ctrl+Z / Cmd+Z                  — undo
        //   Ctrl+Shift+Z / Cmd+Shift+Z      — redo
        //   Ctrl+Y                          — redo (alternative binding)
        //   Ctrl+D                          — duplicate the selection
        //   Delete / Backspace              — delete the selection
        //   Escape                          — close the properties modal
        //                                     (first), clear the selection
        //                                     (second, not from fields)
        //   Arrow keys (Shift = ×10)        — nudge the selection
        //
        // Undo/Redo is the SAME code path as the toolbar buttons (undo()/
        // redo() on the withHistory store), and the buttons stay in sync
        // with the stacks through the store's onChange callback
        // (undoCount/redoCount drive :disabled). The text-context guard
        // (isTextEditingContext) covers <input> of every text-like type,
        // <textarea>, <select> and contenteditable, so Ctrl+Z inside a
        // field is left to the browser's native text undo and never
        // reverts the document. Combinations carrying Alt are ignored.
        _bindKeys() {
            document.addEventListener('keydown', (e) => {
                const t = e.target;
                // Two guards on purpose. Undo/Redo uses the type-aware one
                // (text-like <input>, <textarea>, <select>, contenteditable,
                // via target OR document.activeElement) — that is exactly the
                // context where the browser has a native text undo to yield
                // to. The other shortcuts keep the original tag-based guard
                // so their behaviour is unchanged.
                const inTextField = isTextEditingContext(t, document);
                const inField = isFormControlTarget(t);

                if ((e.ctrlKey || e.metaKey) && !e.altKey) {
                    // Undo/Redo — the type-aware guard only, so the hotkey
                    // also works while a toolbar button or a radio holds
                    // focus, and yields inside any text-editing context
                    const action = undoRedoAction(e);
                    if (action === 'undo' && !inTextField) {
                        e.preventDefault();
                        this.undo();
                        return;
                    }
                    if (action === 'redo' && !inTextField) {
                        e.preventDefault();
                        this.redo();
                        return;
                    }
                    // Ctrl+D keeps the original tag-based guard (unchanged)
                    if (!inField &&
                        (e.code === 'KeyD' || (!e.code && e.key.toLowerCase() === 'd'))) {
                        e.preventDefault();
                        this.duplicateBlock();
                        return;
                    }
                }

                if (e.key === 'Escape') {
                    if (this.showPropsModal) {
                        e.preventDefault();
                        this.closePropsModal();
                    } else if (this.placementType) {
                        // Esc cancels an armed placement mode first
                        e.preventDefault();
                        this.cancelPlacement();
                    } else if (!inField) {
                        this.clearSelection();
                    }
                    return;
                }

                if (inField) return;

                if (e.key === 'Delete' || e.key === 'Backspace') {
                    if (this.selectedIds.length) {
                        e.preventDefault();
                        this.deleteSelection();
                    }
                } else if (this.selectedIds.length && e.key.startsWith('Arrow')) {
                    e.preventDefault();
                    const step = e.shiftKey ? 10 : 1;
                    const dx = e.key === 'ArrowLeft' ? -step
                        : e.key === 'ArrowRight' ? step : 0;
                    const dy = e.key === 'ArrowUp' ? -step
                        : e.key === 'ArrowDown' ? step : 0;
                    this._nudgeSelection(dx, dy);
                }
            });
        },

        async undo() {
            if (!this.store.canUndo) return;
            await this.store.undo();
            await this._syncStateFromStore();
        },

        async redo() {
            if (!this.store.canRedo) return;
            await this.store.redo();
            await this._syncStateFromStore();
        },

        // After undo/redo the store is the source of truth — reload the
        // block list and re-render, dropping selection/edit state for
        // blocks that no longer exist.
        async _syncStateFromStore() {
            const data = await this.store.load();
            this.blocks = this._flattenBlocks(data.blocks || []);
            this.layoutWidth = data.width != null ? data.width : null;
            this.layoutHeight = data.height != null ? data.height : null;
            this._reorderBlocks();
            // Drop selected ids of blocks that no longer exist
            this.selectedIds = this.selectedIds.filter(id =>
                this.blocks.some(b => b.id === id));
            if (this.editingBlock && !this.blocks.some(b => b.id === this.editingBlock.id)) {
                this.editingBlock = null;
            }
            await this.refreshRender();
        },

        // ── Char-size measurement ───────────────────────────────

        // Wait for the canvas web-font (JetBrains Mono) to be loaded before
        // measuring character metrics. With font-display: swap the browser
        // first paints the ASCII art in a fallback face; measuring during
        // that window can pick up a fallback whose advance differs on a
        // mobile browser, misaligning the block overlays against the art.
        // document.fonts is undefined only in very old engines — resolve
        // immediately then. A timeout bounds the wait so a failed font load
        // never blocks the editor.
        _waitForCanvasFont() {
            if (!document.fonts || !document.fonts.load) return Promise.resolve();
            const loaded = document.fonts
                .load('400 11px "JetBrains Mono"', '─│┌┐└┘├┤┬┴┼█▀▄')
                .then(() => document.fonts.ready)
                .catch(() => {});
            return Promise.race([
                loaded,
                new Promise((resolve) => setTimeout(resolve, 2000)),
            ]);
        },

        _measureCharSize() {
            const art = document.querySelector('.canvas-container .ascii-art');
            if (!art) return;
            // Measure character width from a span (getBoundingClientRect works)
            const sample = document.createElement('span');
            sample.style.fontFamily = getComputedStyle(art).fontFamily;
            sample.style.fontSize = getComputedStyle(art).fontSize;
            sample.style.fontWeight = getComputedStyle(art).fontWeight;
            sample.textContent = 'W';
            art.appendChild(sample);
            this.charWidth = sample.getBoundingClientRect().width;
            art.removeChild(sample);
            // Use computed line-height — it's the actual pixel value
            // the browser uses for each row, regardless of how
            // line-height: 1.2 is parsed (unitless vs %).
            const lh = getComputedStyle(art).lineHeight;
            this.charHeight = parseFloat(lh) || 14;
        },

        // ── Pixel → grid conversion ─────────────────────────────
        // Coordinate origin: top-left of .render-wrapper content area.
        // Offset = wrapper padding only (container has no padding now).
        // "Content px" — coordinates in the scrollable canvas content
        // (they scroll with the art, like the block overlays).

        _clientToContent(clientX, clientY) {
            const container = document.querySelector('.canvas-container');
            if (!container) return { x: 0, y: 0 };
            const rect = container.getBoundingClientRect();
            // The canvas may be scrolled — account for the scroll offset so
            // the mapping stays correct when the art is scrolled under the
            // cursor (or the cursor is outside the visible area).
            return {
                x: clientX - rect.left + container.scrollLeft,
                y: clientY - rect.top + container.scrollTop,
            };
        },

        _pixelToGrid(px, py) {
            if (!this.charWidth) return { x: 0, y: 0 };
            const c = this._clientToContent(px, py);
            const pad = 16; // wrapper padding only
            const gx = Math.max(0, (c.x - pad) / this.charWidth);
            const gy = Math.max(0, (c.y - pad) / this.charHeight);
            // Blocks may be placed outside the layout bounds — the canvas
            // origin (0,0) is the only hard limit; there is no upper limit.
            return { x: Math.floor(gx), y: Math.floor(gy) };
        },

        _contentToGrid(cx, cy) {
            if (!this.charWidth) return { x: 0, y: 0 };
            const pad = 16;
            return {
                x: Math.max(0, (cx - pad) / this.charWidth),
                y: Math.max(0, (cy - pad) / this.charHeight),
            };
        },

        // ── Container (nesting) geometry ───────────────────────
        // this.blocks is a flat list: children carry coordinates RELATIVE
        // to their parent. The renderer places a child at the parent's
        // origin + 1-cell padding + the child's relative offset, so every
        // geometry check (hit-test, selection, overlays) must work in
        // absolute (canvas) coordinates.

        // Which side of a `box` parent the block is attached to — the
        // attach conditions of todo-0074/0075/0077 (header: relative
        // y < 0; footer: y + h > inner_h; sidebar: x < 0 / x + w >
        // inner_w; both sidebar sides clipped → left wins, same
        // tie-break as the renderer). Returns 'top' / 'bottom' /
        // 'left' / 'right', or null when the block is not attached.
        // Single source for `_absoluteRect` and the sticky-resize
        // anchors (task 0080); mirrors `_plan_attached` /
        // `planAttached`.
        _attachedSide(block) {
            if (!block.parent_id) return null;
            const parent = this.blocks.find(b => b.id === block.parent_id);
            if (!parent || parent.block_type !== 'box') return null;
            if (block.block_type === 'header' && block.y < 0) return 'top';
            if (block.block_type === 'footer'
                && block.y + block.height > parent.height - 2) return 'bottom';
            if (block.block_type === 'sidebar') {
                if (block.x < 0) return 'left';
                if (block.x + block.width > parent.width - 2) return 'right';
            }
            return null;
        },

        // Absolute (canvas) rectangle of a block — walks up the parent
        // chain, adding the 1-cell container padding at each level. An
        // attached chrome block (header todo-0007 / footer todo-0008 with
        // its border clipped by the box's top/bottom edge; sidebar todo-0009
        // clipped by its left/right edge) is drawn at its effective geometry
        // — flush with that inner edge at the full inner extent, the stored
        // parallel dimension ignored while attached. The effective rect comes
        // from PGRenderer.planAttached, so it also carries the corner trim the
        // renderer applies when a sibling chrome block wins the shared corner
        // (e.g. a header shortened by a dominant sidebar) — keeping selection
        // frame / hit-test aligned with the rendered ASCII. A block merely
        // touching the edge is not clipped and uses its stored geometry.
        _absoluteRect(block) {
            const directParent = block.parent_id
                ? this.blocks.find(b => b.id === block.parent_id)
                : null;

            // Attached chrome (header/footer/sidebar in a box): reuse the
            // renderer's own corner-dominance plan (PGRenderer.planAttached
            // mirrors _plan_attached) so the editor's effective rect equals
            // the trimmed ASCII render. A sibling chrome block that wins the
            // shared corner trims this one (e.g. a header narrowed by a
            // dominant sidebar); the old per-block stretch could not see the
            // sibling, so the selection frame / hit-test reached into corner
            // cells where the renderer draws no chrome. planAttached takes
            // the parent in absolute coords + the flat parent-relative block
            // list and returns absolute effective geometry, so an attached
            // block is returned directly (no walk-up).
            if (directParent && this._attachedSide(block)) {
                const pr = this._absoluteRect(directParent);
                const plan = PGRenderer.planAttached(
                    {
                        ...directParent,
                        x: pr.x, y: pr.y, width: pr.width, height: pr.height,
                    },
                    this.blocks,
                ).plan[block.id];
                if (plan && plan.attached) {
                    return { x: plan.x, y: plan.y, width: plan.width, height: plan.height };
                }
                // Degenerate parent (inner < 1): planAttached disables
                // attaching and the renderer draws the child at its stored
                // position — fall through to the normal path below.
            }

            let x = block.x;
            let y = block.y;
            let width = block.width;
            let height = block.height;
            let pid = block.parent_id;
            while (pid) {
                const parent = this.blocks.find(b => b.id === pid);
                if (!parent) break;
                x = parent.x + 1 + x;
                y = parent.y + 1 + y;
                pid = parent.parent_id;
            }
            return { x, y, width, height };
        },

        // Convert an absolute (canvas) position to the relative position
        // inside the given parent (the 1-cell container padding is removed).
        _absToRel(absX, absY, parent) {
            const pr = this._absoluteRect(parent);
            return { x: absX - (pr.x + 1), y: absY - (pr.y + 1) };
        },

        // True if the box has at least one attached chrome child — the
        // sticky-resize clamp (min 4×4, task 0080) applies only to those.
        _hasAttachedChildren(box) {
            return this.blocks.some(
                c => c.parent_id === box.id && this._attachedSide(c)
            );
        },

        // Sticky attach (todo-0010, task 0080): after a `box` resize the
        // already-attached chrome children are re-anchored so their attach
        // condition stays true for the box's NEW inner size:
        //   top:    y' = min(y + N, -1)
        //   bottom: y' = max(y + N, inner_h' - h + 1)
        //   left:   x' = min(x + M, -1)
        //   right:  x' = max(x + M, inner_w' - w + 1)
        // N/M are the box's saved position deltas — the chrome is carried
        // by the box and the terms only keep the attach-gap bookkeeping
        // (a gap collapses to touching, agreed 2026-11-10); the max/min
        // clamps against the new inner size are what keep the attachment
        // when the box grows. Must be called before the box's saved
        // geometry is mutated (the attach side is evaluated on the old
        // state). Returns batchBlocks-ready { id, x, y } updates.
        _anchorAttachedChildren(box, newWidth, newHeight, N, M) {
            const innerW = newWidth - 2;
            const innerH = newHeight - 2;
            const updates = [];
            for (const c of this.blocks) {
                if (c.parent_id !== box.id) continue;
                const side = this._attachedSide(c);
                if (!side) continue;
                let x = c.x;
                let y = c.y;
                if (side === 'top') y = Math.min(c.y + N, -1);
                else if (side === 'bottom') y = Math.max(c.y + N, innerH - c.height + 1);
                else if (side === 'left') x = Math.min(c.x + M, -1);
                else x = Math.max(c.x + M, innerW - c.width + 1);
                if (x !== c.x || y !== c.y) updates.push({ id: c.id, x, y });
            }
            return updates;
        },

        // Ids of a block and all of its descendants (BFS over the flat list).
        _subtreeIds(blockId) {
            const ids = [blockId];
            for (let i = 0; i < ids.length; i++) {
                const current = ids[i];
                for (const b of this.blocks) {
                    if (b.parent_id === current) ids.push(b.id);
                }
            }
            return ids;
        },

        // True if the block is a descendant of the given ancestor
        // (walks up the parent chain).
        _isInSubtree(block, ancestorId) {
            let pid = block.parent_id;
            while (pid) {
                if (pid === ancestorId) return true;
                pid = (this.blocks.find(b => b.id === pid) || {}).parent_id;
            }
            return false;
        },

        // Number of ancestors of a block (root = 0).
        _depth(blockId) {
            let d = 0;
            let pid = (this.blocks.find(b => b.id === blockId) || {}).parent_id;
            while (pid) {
                d++;
                pid = (this.blocks.find(b => b.id === pid) || {}).parent_id;
            }
            return d;
        },

        // The selection's bounding box in absolute (canvas) grid coords —
        // the block's own rect for a single selection, the union of all
        // selected blocks' rects for a multi-selection. Null when nothing
        // is selected.
        _selectionBBox() {
            const sel = this.selectedBlocks;
            if (!sel.length) return null;
            const rects = sel.map(b => this._absoluteRect(b));
            const x = Math.min(...rects.map(r => r.x));
            const y = Math.min(...rects.map(r => r.y));
            return {
                x, y,
                width: Math.max(...rects.map(r => r.x + r.width)) - x,
                height: Math.max(...rects.map(r => r.y + r.height)) - y,
            };
        },

        // The container that a point falls into: the innermost container
        // whose absolute area contains the point. excludeIds — block ids to
        // ignore (the dragged block's own subtree, so a container cannot be
        // dropped into itself or its descendants — that would be a cycle).
        // Containers: box and grid (todo-0005).
        _findDropContainer(cx, cy, excludeIds) {
            const candidates = this.blocks.filter(b => {
                if (b.block_type !== 'box' && b.block_type !== 'grid') return false;
                if (excludeIds && excludeIds.includes(b.id)) return false;
                const r = this._absoluteRect(b);
                return cx >= r.x && cy >= r.y &&
                    cx < r.x + r.width && cy < r.y + r.height;
            });
            if (!candidates.length) return null;
            // Innermost = the candidate with the most ancestors
            let best = candidates[0];
            let bestDepth = this._depth(best.id);
            for (const c of candidates) {
                const d = this._depth(c.id);
                if (d > bestDepth) { best = c; bestDepth = d; }
            }
            return best;
        },

        // Boxes that will become the parent of the dragged block(s) on
        // mouseup — the live drop-target highlight. Mirrors the commit
        // rules exactly (single: _commitBlockMove, group: _commitGroupMove),
        // so the highlight always matches the actual re-parenting.
        _moveDropTargets() {
            const targets = new Set();
            if (this.dragMode !== 'move') return targets;

            if (this.dragGroup && this.dragGroupOriginal) {
                const dx = this.dragGroupDx;
                const dy = this.dragGroupDy;
                if (dx === 0 && dy === 0) return targets;
                const exclude = [...new Set(
                    this.dragGroupOriginal.flatMap(o => this._subtreeIds(o.id))
                )];
                const inGroup = new Set(this.dragGroupOriginal.map(o => o.id));
                for (const o of this.dragGroupOriginal) {
                    const b = this.blocks.find(bl => bl.id === o.id);
                    if (!b) continue;
                    if (b.parent_id && inGroup.has(b.parent_id)) continue;
                    const r = this._absoluteRect(b);
                    const container = this._findDropContainer(
                        r.x + dx + b.width / 2, r.y + dy + b.height / 2, exclude
                    );
                    if (container && !this._isInSubtree(b, container.id)) {
                        targets.add(container.id);
                    }
                }
            } else if (this.dragBlock && this.dragGridX >= 0) {
                const b = this.dragBlock;
                const container = this._findDropContainer(
                    this.dragGridX + b.width / 2, this.dragGridY + b.height / 2,
                    this._subtreeIds(b.id)
                );
                if (container) targets.add(container.id);
            }
            return targets;
        },

        // Sync the .block-preview--drop-target class with the given box ids
        // (no argument = the live move-drag targets).
        _updateDropTargetHighlight(ids) {
            const targets = ids === undefined
                ? this._moveDropTargets()
                : (ids instanceof Set ? ids : new Set(ids));
            const canvas = document.querySelector('.canvas-container');
            if (!canvas) return;
            for (const id of this.dropTargetIds) {
                if (targets.has(id)) continue;
                const el = canvas.querySelector('.block-preview[data-block-id="' + id + '"]');
                if (el) el.classList.remove('block-preview--drop-target');
            }
            for (const id of targets) {
                if (this.dropTargetIds.includes(id)) continue;
                const el = canvas.querySelector('.block-preview[data-block-id="' + id + '"]');
                if (el) el.classList.add('block-preview--drop-target');
            }
            this.dropTargetIds = [...targets];
        },

        _clearDropTargetHighlight() {
            this._updateDropTargetHighlight([]);
        },

        // ── Preview overlay ─────────────────────────────────────

        _showPreview(gx, gy) {
            this.dragGridX = gx;
            this.dragGridY = gy;
            if (this.previewEl) {
                // padding_offset matches .render-wrapper padding (16px) so the
                // drag preview aligns with server-rendered block overlays.
                const pad = 16;
                this.previewEl.style.left = (pad + gx * this.charWidth) + 'px';
                this.previewEl.style.top = (pad + gy * this.charHeight) + 'px';
            }
        },

        _ensurePreviewEl() {
            if (this.previewEl) return this.previewEl;
            const container = document.querySelector('.canvas-container');
            if (!container) return null;
            const el = document.createElement('div');
            el.className = 'drag-preview';
            el.style.position = 'absolute';
            el.style.pointerEvents = 'none';
            el.style.width = (20 * this.charWidth) + 'px';
            el.style.height = (3 * this.charHeight) + 'px';
            el.style.border = '2px dashed #e94560';
            el.style.borderRadius = '4px';
            el.style.background = 'rgba(233, 69, 96, 0.15)';
            el.style.display = 'none';
            const overlay = container.querySelector('.canvas-drag-overlay');
            if (overlay) {
                overlay.appendChild(el);
                this.previewEl = el;
            }
            return el;
        },

        _hidePreview() {
            if (this.previewEl) {
                this.previewEl.style.display = 'none';
            }
        },

        _setPreviewMode(mode) {
            if (!this.previewEl) return;
            if (mode === 'resize') {
                this.previewEl.style.border = '2px solid #2ecc71';
                this.previewEl.style.background = 'rgba(46, 204, 113, 0.15)';
            } else {
                this.previewEl.style.border = '2px dashed #e94560';
                this.previewEl.style.background = 'rgba(233, 69, 96, 0.15)';
            }
        },

        // ── Marquee (rubber-band) selection ─────────────────────

        _ensureMarqueeEl() {
            if (this.marqueeEl) return this.marqueeEl;
            const overlay = document.querySelector('.canvas-container .canvas-drag-overlay');
            if (!overlay) return null;
            const el = document.createElement('div');
            el.className = 'marquee';
            el.style.display = 'none';
            overlay.appendChild(el);
            this.marqueeEl = el;
            return el;
        },

        _updateMarquee() {
            const m = this.marquee;
            const el = this.marqueeEl;
            if (!m || !el) return;
            el.style.left = Math.min(m.startX, m.curX) + 'px';
            el.style.top = Math.min(m.startY, m.curY) + 'px';
            el.style.width = Math.abs(m.curX - m.startX) + 'px';
            el.style.height = Math.abs(m.curY - m.startY) + 'px';
            el.style.display = 'block';
        },

        _hideMarquee() {
            if (this.marqueeEl) {
                this.marqueeEl.style.display = 'none';
            }
        },

        // The marquee rectangle in (fractional) grid coordinates.
        _marqueeGridRect() {
            const m = this.marquee;
            const a = this._contentToGrid(Math.min(m.startX, m.curX), Math.min(m.startY, m.curY));
            const b = this._contentToGrid(Math.max(m.startX, m.curX), Math.max(m.startY, m.curY));
            return { x1: a.x, y1: a.y, x2: b.x, y2: b.y };
        },

        // Blocks fully inside the marquee rectangle (partial overlap
        // does not select). The marquee rect is in absolute (canvas)
        // coordinates, so compare against each block's absolute rect.
        _marqueeHits() {
            const r = this._marqueeGridRect();
            return this.blocks.filter(bl => {
                const ar = this._absoluteRect(bl);
                return ar.x >= r.x1 && ar.y >= r.y1 &&
                    ar.x + ar.width <= r.x2 && ar.y + ar.height <= r.y2;
            });
        },

        // ── Global pointer-up (catches releases outside the canvas) ──
        // Pointer Events replace the old mouse listeners (Этап 1, issue
        // #4): one code path for mouse, touch and pen. pointercancel
        // (the browser took the gesture — e.g. a scroll under an
        // un-prevented touch) aborts the drag exactly like a release.

        _bindGlobalPointerUp() {
            document.addEventListener('pointerup', (e) => this._onGlobalPointerUp(e));
            document.addEventListener('pointercancel', (e) => this._onGlobalPointerUp(e));
        },

        // ── Global pointer-move (drag continues outside the canvas) ──
        // Bound on document so a move/resize drag keeps tracking when the
        // pointer leaves the canvas — blocks may be placed past the right
        // and bottom edge of the visible area. A mouse pointer keeps
        // working without capture; for touch the canvas captures the
        // pointer on pointerdown (setPointerCapture), which both routes
        // the events here and stops the browser from firing compatibility
        // mouse events.

        _bindGlobalPointerMove() {
            document.addEventListener('pointermove', (e) => this._onGlobalPointerMove(e));
        },

        // ── File drop import (drag a JSON file onto the page) ──
        // Document-level, so a file dropped anywhere on the page is
        // imported — including on the canvas, whose own drop handler
        // only deals with palette drags. preventDefault on dragover and
        // drop suppresses the browser's default action for a file drop
        // (navigating to the file). Palette drags carry 'text/plain',
        // never 'Files', so they are left alone.

        _isFileDrag(e) {
            return !!(e.dataTransfer && e.dataTransfer.types.includes('Files'));
        },

        _bindFileDrop() {
            document.addEventListener('dragover', (e) => {
                if (!this._isFileDrag(e)) return;
                e.preventDefault();
                document.body.classList.add('file-drop-active');
            });
            document.addEventListener('drop', (e) => {
                if (!this._isFileDrag(e)) return;
                e.preventDefault();
                document.body.classList.remove('file-drop-active');
                const file = e.dataTransfer.files && e.dataTransfer.files[0];
                if (!file) return;
                const reader = new FileReader();
                reader.onload = () => this._applyImport(String(reader.result));
                reader.onerror = () => alert('Could not read the file.');
                reader.readAsText(file);
            });
            document.addEventListener('dragleave', (e) => {
                // relatedTarget is null only when the drag left the
                // window; moves between child elements keep it set.
                if (e.relatedTarget) return;
                document.body.classList.remove('file-drop-active');
            });
        },

        _onGlobalPointerMove(e) {
            // A touch press on a palette button that has not resolved yet:
            // past the touch threshold it becomes a palette drag (the
            // finger carries the new block onto the canvas).
            if (this.palettePending) {
                const dx = e.clientX - this.palettePending.startX;
                const dy = e.clientY - this.palettePending.startY;
                if (Math.hypot(dx, dy) > this._dragThreshold()) {
                    this._startPaletteTouchDrag();
                } else {
                    return;
                }
            }
            if (this.modalDrag) {
                this._moveModalDrag(e);
                return;
            }
            if (this.modalSwipe) {
                this._moveModalSwipe(e);
                return;
            }
            if (!this.dragMode) return;
            // Edge auto-scroll is a mouse affordance: a mouse cursor can
            // hover near the viewport edge indefinitely. A touch finger
            // does not — and scrolling the container mid-drag shifts the
            // scroll offset that _pixelToGrid folds into the grid delta,
            // so the block drifts along the scroll axis (the iPhone-13
            // landscape touch-drag regression, issue #4). Touch pans are
            // the canvas scroller's own job (pan-x pan-y at rest).
            if (this.pointerType !== 'touch') {
                this._autoScrollCanvas(e);
            }
            this.onCanvasPointerMove(e);
        },

        // Drag threshold in CSS px: a finger wobbles, a mouse does not.
        // ~10px for touch (issue #4), the historical 3px for mouse/pen.
        _dragThreshold() {
            return this.pointerType === 'touch' ? 10 : 3;
        },

        // Whether a pointer event belongs to a mouse/pen gesture (as opposed
        // to touch). Falls back to the gesture type recorded at pointerdown
        // when the event itself carries no pointerType (synthetic events in
        // the node tests). Mouse/pen drags over a `draggable` element are
        // HTML5 drag-and-drop — the pointer gesture is cancelled by the
        // browser, so a `pointercancel` for them is not a release.
        _isMouseGesture(e) {
            const t = (e && e.pointerType) || this.pointerType || 'mouse';
            return t === 'mouse' || t === 'pen';
        },

        // Long-press duration (ms) for the touch-only gestures: toggle a
        // block into the multi-selection, arm the palette placement mode.
        _longPressMs() { return 500; },

        _armLongPress(fn) {
            this._cancelLongPress();
            this.longPressTimer = setTimeout(() => {
                this.longPressTimer = null;
                fn();
            }, this._longPressMs());
        },

        _cancelLongPress() {
            if (this.longPressTimer) {
                clearTimeout(this.longPressTimer);
                this.longPressTimer = null;
            }
        },

        // Route the whole gesture to this element regardless of where the
        // pointer travels (touch especially — without capture the browser
        // retargets the events and fires compatibility mouse events).
        _capturePointer(e) {
            const el = e.currentTarget;
            if (el && typeof el.setPointerCapture === 'function' && e.pointerId != null) {
                try { el.setPointerCapture(e.pointerId); } catch (err) { /* not capturable */ }
            }
        },

        // DOM-free guard: the pointer helpers run in node tests where
        // there is no document.
        _hasDom() {
            return typeof document !== 'undefined';
        },

        // touch-action for the duration of a gesture (issue #4): the
        // canvas is a two-axis scroller at rest (pan-x pan-y in CSS);
        // while a drag is in flight the browser must not steal the
        // gesture for scrolling. Set imperatively on pointerdown so the
        // change lands before the browser commits to a gesture.
        _setCanvasInteracting(on) {
            if (!this._hasDom()) return;
            const container = document.querySelector('.canvas-container');
            if (container) container.classList.toggle('is-interacting', !!on);
        },

        // Edge auto-scroll: while dragging near the canvas edge, scroll the
        // canvas so the drag target stays visible.
        _autoScrollCanvas(e) {
            const container = document.querySelector('.canvas-container');
            if (!container) return;
            const rect = container.getBoundingClientRect();
            const margin = 40;
            const maxStep = 16;

            if (e.clientX > rect.right - margin &&
                container.scrollLeft + container.clientWidth < container.scrollWidth) {
                const over = (e.clientX - (rect.right - margin)) / margin;
                container.scrollLeft += Math.min(maxStep, over * maxStep);
            } else if (e.clientX < rect.left + margin && container.scrollLeft > 0) {
                const over = ((rect.left + margin) - e.clientX) / margin;
                container.scrollLeft -= Math.min(maxStep, over * maxStep);
            }

            if (e.clientY > rect.bottom - margin &&
                container.scrollTop + container.clientHeight < container.scrollHeight) {
                const over = (e.clientY - (rect.bottom - margin)) / margin;
                container.scrollTop += Math.min(maxStep, over * maxStep);
            } else if (e.clientY < rect.top + margin && container.scrollTop > 0) {
                const over = ((rect.top + margin) - e.clientY) / margin;
                container.scrollTop -= Math.min(maxStep, over * maxStep);
            }
        },

        _onGlobalPointerUp(e) {
            // A palette press that never became a drag or a long-press:
            // release = a plain tap → add the block at (1,1) (the click
            // path; @click does not fire for a touch press on a
            // draggable button, so the tap is resolved here).
            if (this.palettePending) {
                const p = this.palettePending;
                this._cancelLongPress();
                this.palettePending = null;
                // A tap (not cancelled by the browser taking the gesture
                // for a sidebar scroll) adds the block at (1,1).
                if (!p.resolved && e && e.type !== 'pointercancel') {
                    this.paletteTapHandled = true;
                    this.addBlock(p.type);
                }
                return;
            }
            if (this.modalDrag) {
                this.modalDrag = null;
                return;
            }
            if (this.modalSwipe) {
                const swiped = this.modalSwipeDy;
                this.modalSwipe = null;
                this.modalSwipeDy = 0;
                if (e && e.type !== 'pointercancel' && swiped >= 64) {
                    this.closePropsModal();
                }
                return;
            }
            if (!this.dragMode) return;

            // A MOUSE palette drag is an HTML5 drag-and-drop: the browser
            // fires `pointercancel` immediately after `dragstart` (the
            // pointer gesture is converted into a DnD operation — Pointer
            // Events spec). That cancel is NOT a release. Treating it as one
            // created the block at the cancel point (the palette, clamped to
            // (0,0)) and cleared dragMode, so the real canvas `drop` bailed
            // out and the drop coordinates were lost (regression after MR #9,
            // which moved the global listeners to Pointer Events). The mouse
            // palette drag is finished by `drop` (creation) and `dragend`
            // (state); a cancel must leave dragMode live.
            if (this.dragMode === 'palette' && this._isMouseGesture(e)) {
                return;
            }

            if (this.dragMode === 'pending') {
                // The pointer didn't move past the threshold: it's a tap,
                // not a drag.
                // Touch double-tap on the same block opens the inline
                // content editor (the dblclick bonus — browsers do not
                // reliably synthesize dblclick for a tap on the canvas).
                // Checked first so it fires whether or not the block was
                // already selected (the second tap lands inside the
                // selection bbox).
                if (this.pointerType === 'touch' && this.pendingBlock &&
                    this.lastTapBlockId === this.pendingBlock.id &&
                    Date.now() - this.lastTapAt < 400) {
                    const tapped = this.pendingBlock;
                    this.lastTapBlockId = null;
                    this._clearDragState();
                    this.startTextEdit(tapped);
                    return;
                }
                if (this.longPressFired) {
                    // Long-press on touch — the multi-select toggle the
                    // modifier keys do on a mouse.
                    if (this.pendingBlock) this.toggleSelect(this.pendingBlock.id);
                    this.longPressFired = false;
                } else if (this.dragSelection) {
                    // Pressed inside the existing selection and released
                    // without moving — keep the selection as-is. Record the
                    // tap so a second tap on this block is a double-tap.
                    if (this.pointerType === 'touch' && this.pendingBlock) {
                        this.lastTapBlockId = this.pendingBlock.id;
                        this.lastTapAt = Date.now();
                    }
                } else if (this.pendingToggle && this.pendingBlock) {
                    // Shift/Ctrl+click on a block → toggle it in the selection
                    this.toggleSelect(this.pendingBlock.id);
                } else if (this.pendingBlock) {
                    // Plain click on a block → select it alone (the double-
                    // tap edit was handled above).
                    this.lastTapBlockId = this.pendingBlock.id;
                    this.lastTapAt = Date.now();
                    this.selectBlock(this.pendingBlock.id);
                } else {
                    this.lastTapBlockId = null;
                    this.clearSelection();
                    // A tap on empty canvas also dismisses the mobile
                    // palette/elements sheet (Этап 2, issue #5).
                    this._closeCanvasSheets();
                }
                this._clearDragState();
                return;
            }

            if (this.dragMode === 'marquee' && this.marquee) {
                const m = this.marquee;
                const moved = Math.hypot(m.curX - m.startX, m.curY - m.startY)
                    > this._dragThreshold();
                if (moved) {
                    const hits = this._marqueeHits().map(b => b.id);
                    if (m.add) {
                        // Shift+marquee: add to the current selection
                        const merged = this.selectedIds.slice();
                        for (const id of hits) {
                            if (!merged.includes(id)) merged.push(id);
                        }
                        this.selectedIds = merged;
                    } else {
                        this.selectedIds = hits;
                    }
                    this._markSelectedPreviews();
                    if (hits.length) this._autoOpenPropsSheet();
                } else if (this.placementType) {
                    // Placement mode (touch palette flow): a tap on the
                    // canvas drops the armed block type at the tap point.
                    const type = this.placementType;
                    this.placementType = null;
                    const pos = this._contentToGrid(m.startX, m.startY);
                    this._createBlockAt(type, Math.floor(pos.x), Math.floor(pos.y));
                } else if (!m.add) {
                    // A plain click on empty canvas clears the selection
                    this.clearSelection();
                }
                this._clearDragState();
                return;
            }

            // Touch palette drag: the release creates the block where the
            // finger ended (the mouse equivalent is onCanvasDrop).
            if (this.dragMode === 'palette' && this.dragType) {
                const pos = this._pixelToGrid(e.clientX, e.clientY);
                this._createBlockAt(this.dragType, pos.x, pos.y);
                this._clearDragState();
                return;
            }

            if (this.dragMode === 'move' && this.dragBlock) {
                if (this.dragGroup) {
                    this._commitGroupMove();
                } else if (this.dragGridX >= 0) {
                    this._commitBlockMove();
                }
            }

            if (this.dragMode === 'resize' && this.dragBlock) {
                this._commitBlockResize();
            }

            this._clearDragState();
        },

        _clearDragState() {
            this._cancelLongPress();
            this.longPressFired = false;
            this.dragMode = null;
            this.dragType = null;
            this.dragBlock = null;
            this.dragGroup = false;
            this.dragSelection = false;
            this.dragGroupOriginal = null;
            this.dragGroupAnchor = null;
            this.dragGroupDx = 0;
            this.dragGroupDy = 0;
            this.resizeGroup = false;
            this.resizeOriginal = null;
            this.resizeCorner = 'se';
            this.pendingBlock = null;
            this.pendingToggle = false;
            this.marquee = null;
            this._hidePreview();
            this.previewEl = null;
            this._clearDropTargetHighlight();
            this._hideMarquee();
            // Restore the container clipping released during a group move
            // (on a successful commit the DOM is rebuilt anyway).
            this._restoreClipping();
            this._setCanvasInteracting(false);
            const sel = document.querySelector('.canvas-container .block-selection');
            if (sel) sel.style.transform = '';
        },

        // ── Resize handle binding ───────────────────────────────
        // The per-block corner handle is a hover affordance for a mouse:
        // its visibility is pure CSS now (`@media (hover: hover)` shows it
        // on .block-preview:hover) — the old JS mouseenter/mouseleave
        // toggling is gone (issue #4). On touch there is no hover, so the
        // handle is hidden and the resize entry point is the selection
        // frame's corner handles, which are shown by selection and carry
        // an enlarged touch target.

        _bindResizeHandles() {
            const canvas = document.querySelector('.canvas-container');
            if (!canvas) return;
            const previews = canvas.querySelectorAll('.block-preview');
            previews.forEach(preview => {
                const handle = preview.querySelector('.resize-handle');
                if (!handle) return;

                // Remove old listener by cloning (preserves other listeners)
                const newHandle = handle.cloneNode(true);
                handle.parentNode.replaceChild(newHandle, handle);
                newHandle.addEventListener('pointerdown', (e) => this.onResizeHandlePointerDown(e));
            });
        },

        onResizeHandlePointerDown(e) {
            if (e.pointerType === 'mouse' && e.button !== 0) return;

            const blockPreview = e.target.closest('.block-preview');
            if (!blockPreview) return;

            const block = this.blocks.find(b => b.id === blockPreview.dataset.blockId);
            if (!block) return;

            // Hover-resize does not select the block — the selection
            // (and the properties panel) only changes on a click.
            this._startResizeDrag(block, e);
        },

        // Corner resize handle on the selection frame (visible while a
        // block is selected, no hover needed). For a multi-selection the
        // frame is the group's bounding box — the handle resizes the whole
        // group. The dragged corner follows the mouse, the opposite corner
        // stays in place.
        onSelectionResizePointerDown(e) {
            if (e.pointerType === 'mouse' && e.button !== 0) return;

            if (!this.selectedBlock) return;

            const handle = e.target.closest('.sel-resize');
            const corner = handle && handle.dataset.corner
                ? handle.dataset.corner
                : 'se';
            this._startResizeDrag(this.selectedBlock, e, corner);
        },

        // ── Grid partition handles (0067) ──────────────────────
        // A handle on an inner partition of a selected grid: dragging it
        // redistributes the two adjacent columns/rows (their sum stays
        // constant, min 1 cell each). The handle itself is the live
        // preview (it slides along the partition line); the ASCII art is
        // re-rendered on commit (mouseup → updateBlock → refreshRender).
        onGridHandlePointerDown(e) {
            if (e.pointerType === 'mouse' && e.button !== 0) return;

            const b = this.selectedBlock;
            if (!b || b.block_type !== 'grid') return;

            const handle = e.target.closest('.grid-handle');
            if (!handle) return;
            const axis = handle.dataset.axis; // 'v' — vertical partition (columns)
            const index = parseInt(handle.dataset.index, 10); // 1-based
            if (!axis || !(index >= 1)) return;

            const framed = b.border_style !== 'none' && b.width >= 2 && b.height >= 2;
            const innerW = framed ? b.width - 2 : b.width;
            const innerH = framed ? b.height - 2 : b.height;
            const split = PGRenderer.gridSplit(b.meta || {}, innerW, innerH);
            const widths = axis === 'v'
                ? this._axisWidths(split.colX)
                : this._axisWidths(split.rowY);
            if (widths.length !== (axis === 'v' ? split.effCols : split.effRows)) return;

            const r = this._absoluteRect(b);
            this.gridDrag = {
                axis, index,
                blockId: b.id,
                widths,
                startWidths: widths.slice(),
                innerW, innerH,
                offX: framed ? 1 : 0,
                offY: framed ? 1 : 0,
                absX: r.x, absY: r.y,
                el: handle,
                // Bound wrappers — the window listeners don't carry the
                // Alpine component's `this`
                onMove: (ev) => this._onGridHandlePointerMove(ev),
                onUp: () => this._onGridHandlePointerUp(),
            };
            window.addEventListener('pointermove', this.gridDrag.onMove);
            window.addEventListener('pointerup', this.gridDrag.onUp);
            window.addEventListener('pointercancel', this.gridDrag.onUp);
            this._capturePointer(e);
            this._setCanvasInteracting(true);
            e.preventDefault();
            e.stopPropagation();
        },

        // Column/row widths from boundary positions (the differences).
        _axisWidths(x) {
            const w = [];
            for (let i = 1; i < x.length; i++) w.push(x[i] - x[i - 1]);
            return w;
        },

        _onGridHandlePointerMove: function (e) {
            const d = this.gridDrag;
            if (!d) return;
            // e.clientX/Y are viewport coords — convert to content coords
            // (the container offset + scroll) before the grid mapping.
            const c = this._clientToContent(e.clientX, e.clientY);
            const g = this._contentToGrid(c.x, c.y);
            const cursor = d.axis === 'v' ? g.x : g.y;
            const abs = d.axis === 'v' ? d.absX : d.absY;
            const off = d.axis === 'v' ? d.offX : d.offY;
            const i = d.index;
            // The partition's new position relative to the start of the
            // left/top column/row of the pair (before = the sum of the
            // columns/rows before the pair)
            const before = d.widths.slice(0, i - 1).reduce((a, b) => a + b, 0);
            const span = d.widths[i - 1] + d.widths[i];
            let p = Math.round(cursor - abs - off) - before;
            p = Math.max(1, Math.min(span - 1, p));
            d.widths = d.widths.slice();
            d.widths[i - 1] = p;
            d.widths[i] = span - p;
            // Slide the handle (the ghost line) to the new position
            const cell = d.axis === 'v' ? this.charWidth : this.charHeight;
            const pos = (off + before + p) * cell;
            if (d.axis === 'v') d.el.style.left = pos + 'px';
            else d.el.style.top = pos + 'px';
        },

        _onGridHandlePointerUp: function () {
            const d = this.gridDrag;
            if (d) {
                window.removeEventListener('pointermove', d.onMove);
                window.removeEventListener('pointerup', d.onUp);
                window.removeEventListener('pointercancel', d.onUp);
            }
            if (!d) return;
            this.gridDrag = null;
            this._setCanvasInteracting(false);

            const changed = d.widths.some((w, i) => w !== d.startWidths[i]);
            if (!changed) return;

            const b = this.blocks.find(bl => bl.id === d.blockId);
            if (!b) return;
            const key = d.axis === 'v' ? 'col_widths' : 'row_heights';
            const oldMeta = Object.assign({}, b.meta || {});
            const meta = Object.assign({}, b.meta || {});
            meta[key] = d.widths;

            this.store.updateBlock(b.id, { meta }).then((updated) => {
                Object.assign(b, updated);
                this.refreshRender();
            }).catch((err) => {
                b.meta = oldMeta;
                console.error('Failed to resize grid partitions:', err);
            });
        },

        _startResizeDrag(block, e, corner) {
            // A block that is part of a multi-selection resizes the whole
            // group (the selection frame's handle); otherwise just itself.
            const sel = (this.selectedIds.length > 1 && this.selectedIds.includes(block.id))
                ? this.selectedBlocks
                : [block];
            if (!sel.length) return;

            this.pointerType = e.pointerType || 'mouse';
            this._capturePointer(e);
            this._setCanvasInteracting(true);
            this.dragMode = 'resize';
            this.dragBlock = sel[0];
            this.resizeGroup = sel.length > 1;
            this.resizeCorner = corner || 'se';
            if (this.resizeGroup) {
                // Group bbox: the preview tracks the bounding box, each
                // block is resized by the same delta on commit.
                this.resizeOriginal = sel.map(b => ({
                    id: b.id, x: b.x, y: b.y, width: b.width, height: b.height,
                }));
                // Absolute (canvas) coords — children carry relative coords
                const rects = sel.map(b => this._absoluteRect(b));
                const minX = Math.min(...rects.map(r => r.x));
                const minY = Math.min(...rects.map(r => r.y));
                this.resizePreviewX = minX;
                this.resizePreviewY = minY;
                this.resizeStartW = Math.max(...rects.map(r => r.x + r.width)) - minX;
                this.resizeStartH = Math.max(...rects.map(r => r.y + r.height)) - minY;
            } else {
                // The absolute rect — an attached header (todo-0007)
                // resizes from its effective geometry (full inner width).
                const r = this._absoluteRect(block);
                this.resizePreviewX = r.x;
                this.resizePreviewY = r.y;
                this.resizeStartW = r.width;
                this.resizeStartH = r.height;
            }
            this.resizeStartX = this.resizePreviewX;
            this.resizeStartY = this.resizePreviewY;
            this.resizeStartClientX = e.clientX;
            this.resizeStartClientY = e.clientY;
            this.resizePreviewW = this.resizeStartW;
            this.resizePreviewH = this.resizeStartH;

            if (!this.charWidth) {
                this._measureCharSize();
            }

            const preview = this._ensurePreviewEl();
            if (preview) {
                preview.style.width = (this.resizeStartW * this.charWidth) + 'px';
                preview.style.height = (this.resizeStartH * this.charHeight) + 'px';
                preview.style.display = 'block';
                this._setPreviewMode('resize');
                this._showPreview(this.resizePreviewX, this.resizePreviewY);
            }

            e.preventDefault();
            e.stopPropagation();
        },

        // ── Palette ─────────────────────────────────────────────
        // Mouse: HTML5 drag-and-drop (dragstart/drop) stays the primary
        // path. Touch: HTML5 DnD does not fire, so a touch press on a
        // palette button resolves into one of three gestures (issue #4):
        //   • release without moving  → tap: add the block at (1,1)
        //   • move past the threshold  → a palette drag carried onto the
        //     canvas (the canvas pointermove tracks it; the drop reuses
        //     the same placement code as the mouse drop)
        //   • hold ~500ms             → placement mode: the type is armed,
        //     the next tap on the canvas creates the block there

        onPalettePointerDown(e) {
            if (e.pointerType === 'mouse') {
                // Mouse uses @click + HTML5 DnD. Clear any stale touch guard
                // so a real click is not swallowed on hybrid devices.
                this.paletteTapHandled = false;
                return;
            }
            const type = e.target.closest('.palette-btn')?.dataset?.blockType;
            if (!type) return;
            this.pointerType = e.pointerType;
            // Every touch outcome (tap → add, drag → place, long-press →
            // placement mode) sets paletteTapHandled so the synthesized
            // click that follows the release is swallowed and does not
            // add the block twice. The mouse path never reaches here, so
            // its @click keeps working.
            this.paletteTapHandled = false;
            this.palettePending = { type, startX: e.clientX, startY: e.clientY, resolved: false };
            this._armLongPress(() => {
                // Long-press arms placement mode instead of dragging.
                if (this.palettePending) this.palettePending.resolved = true;
                this.palettePending = null;
                this.paletteTapHandled = true; // placement armed; swallow the click
                this.setPlacementType(type);
            });
        },

        // Mouse HTML5 drag-and-drop (kept as the desktop path — issue #4
        // replaces the canvas mouse listeners, not the palette DnD).
        onPaletteDragStart(e) {
            this.dragMode = 'palette';
            this.dragType = e.target.closest('.palette-btn')?.dataset?.blockType;
            if (!this.dragType) {
                this.dragMode = null;
                return;
            }
            e.dataTransfer.effectAllowed = 'copy';
            e.dataTransfer.setData('text/plain', this.dragType);
            // Delay visual so the button doesn't look "dragging"
            requestAnimationFrame(() => {
                if (e.target.closest('.palette-btn')) {
                    e.target.closest('.palette-btn').style.opacity = '0.5';
                }
            });
        },

        onPaletteDragEnd(e) {
            const btn = e.target.closest('.palette-btn');
            if (btn) btn.style.opacity = '';
            if (this.dragMode === 'palette') {
                this._clearDragState();
            }
        },

        // Begin a touch palette drag (the finger carried the button onto
        // the canvas). Mirrors onPaletteDragStart for the mouse path.
        _startPaletteTouchDrag() {
            if (!this.palettePending) return;
            this.palettePending.resolved = true;
            this.dragType = this.palettePending.type;
            this.palettePending = null;
            this.paletteTapHandled = true; // the drag places the block; swallow the click
            this._cancelLongPress();
            this.dragMode = 'palette';
            this._setCanvasInteracting(true);
            const preview = this._ensurePreviewEl();
            if (preview) {
                const d = this._blockDefaults(this.dragType);
                preview.style.width = (d.width * this.charWidth) + 'px';
                preview.style.height = (d.height * this.charHeight) + 'px';
                preview.style.display = 'block';
                this._setPreviewMode('move');
            }
        },

        // Palette button click. On mouse this is the "add at (1,1)" path.
        // On touch the tap was already resolved by the pointer handlers
        // (a synthesized click follows the release), so it is swallowed
        // here to avoid adding the block twice.
        onPaletteClick(type) {
            if (this.paletteTapHandled) {
                this.paletteTapHandled = false;
                return;
            }
            this.addBlock(type);
        },

        // Placement mode: arm/disarm a block type for the next canvas tap.
        setPlacementType(type) {
            this.placementType = (this.placementType === type) ? null : (type || null);
        },

        cancelPlacement() {
            this.placementType = null;
        },

        onCanvasDragOver(e) {
            if (this.dragMode === 'palette') {
                e.currentTarget.classList.add('drag-over');
                // Live drop-target highlight: the innermost box that will
                // become the new block's parent (same rule as onCanvasDrop).
                const pos = this._pixelToGrid(e.clientX, e.clientY);
                const d = this._blockDefaults(this.dragType);
                const container = this._findDropContainer(
                    pos.x + d.width / 2, pos.y + d.height / 2, null
                );
                this._updateDropTargetHighlight(container ? [container.id] : []);
            }
        },

        onCanvasDragLeave(e) {
            // Moving onto a child (a block preview) fires dragleave on the
            // canvas — ignore it so the drag-over state does not flicker.
            if (e.relatedTarget && e.currentTarget.contains(e.relatedTarget)) return;
            e.currentTarget.classList.remove('drag-over');
            this._clearDropTargetHighlight();
        },

        // ── Canvas drop (palette → new block) ───────────────────
        // The mouse HTML5-drop entry point; the actual placement lives in
        // _createBlockAt, shared with the touch palette drag and the
        // placement mode (issue #4).

        onCanvasDrop(e) {
            e.preventDefault();
            if (this.dragMode !== 'palette' || !this.dragType) return;
            const pos = this._pixelToGrid(e.clientX, e.clientY);
            this._createBlockAt(this.dragType, pos.x, pos.y);
            this._clearDragState();
        },

        // Place a new block of `type` whose top-left lands at the grid
        // point (pos.x, pos.y). Shared by the mouse drop, the touch
        // palette drag and placement mode. A block dropped into a box
        // becomes that box's child (relative coords); header/footer/
        // sidebar snap to the box edge (attached chrome).
        _createBlockAt(type, gx, gy) {
            const pos = { x: gx, y: gy };
            const defaults = this._blockDefaults(type);
            const w = defaults.width;
            const h = defaults.height;

            const maxOrder = this.blocks.length > 0
                ? Math.max(...this.blocks.map(b => b.order))
                : 0;

            // Drop into a box: the new block becomes the box's child with
            // coordinates relative to it. The target is the innermost box
            // whose absolute area contains the block's center. Otherwise the
            // block lands on the canvas (absolute coordinates).
            const cx = pos.x + w / 2;
            const cy = pos.y + h / 2;
            const container = this._findDropContainer(cx, cy, null);

            const payload = {
                block_type: type,
                width: w,
                height: h,
                content: defaults.content,
                border_style: defaults.border_style || 'solid',
                order: maxOrder + 1,
            };
            if (container) {
                if (type === 'header' && container.block_type === 'box') {
                    // Attached header (todo-0007): snap to the top of the
                    // box — y=-1 so the top border is clipped by the box's
                    // top edge (the attach condition), at the full inner
                    // width (the renderer stretches it anyway; the stored
                    // width applies once the header is detached).
                    payload.x = 0;
                    payload.y = -1;
                    payload.width = container.width - 2;
                } else if (type === 'footer' && container.block_type === 'box') {
                    // Attached footer (todo-0008): snap to the bottom of
                    // the box — y = inner_h − h + 1 so the bottom border
                    // is clipped by the box's bottom edge (the attach
                    // condition), at the full inner width (the renderer
                    // stretches it anyway; the stored width applies once
                    // the footer is detached).
                    payload.x = 0;
                    payload.y = container.height - 1 - h;
                    payload.width = container.width - 2;
                } else if (type === 'sidebar' && container.block_type === 'box') {
                    // Attached sidebar (todo-0009): snap to the box's left
                    // or right edge — x = -1 (left) / x = inner_w − w + 1
                    // (right) so the side border is clipped by that edge
                    // (the attach condition), at the full inner height (the
                    // renderer stretches it anyway; the stored height
                    // applies once the sidebar is detached). The edge
                    // nearest the drop point wins.
                    const innerW = container.width - 2;
                    const cr = this._absoluteRect(container);
                    const relCenterX = (pos.x + w / 2) - (cr.x + 1);
                    payload.x = relCenterX < innerW / 2 ? -1 : innerW - w + 1;
                    payload.y = 0;
                    payload.height = container.height - 2;
                } else {
                    const rel = this._absToRel(pos.x, pos.y, container);
                    payload.x = rel.x;
                    payload.y = rel.y;
                }
                payload.parent_id = container.id;
            } else {
                payload.x = pos.x;
                payload.y = pos.y;
            }

            return this.store.createBlock(payload).then(block => {
                block._seq = ++this._seqCounter;
                this.blocks.push(block);
                this._reorderBlocks();
                this.refreshRender();
            });
        },

        // ── Canvas pointer press (select / move / marquee) ──────
        // The single entry point for mouse, touch and pen (issue #4).
        // The press is recorded as 'pending'; it resolves on the first
        // move past the pointer-type threshold (drag) or on release
        // (tap: select / toggle / long-press toggle / placement drop).

        onCanvasPointerDown(e) {
            // Only the primary button for a mouse; touch/pen have no button
            if (e.pointerType === 'mouse' && e.button !== 0) return;

            // Ignore clicks inside the inline content editor
            if (e.target.closest('.block-edit-overlay')) return;

            // Ignore clicks on the selection frame icons — the icon sits at the
            // block corner (half outside it), so the cursor maps to a grid cell
            // outside the block and would clear the selection on release.
            if (e.target.closest('.block-selection')) return;

            // Ignore clicks inside the floating properties panel
            if (e.target.closest('.block-props')) return;

            this.pointerType = e.pointerType || 'mouse';
            this._capturePointer(e);
            this._setCanvasInteracting(true);
            // A touch press on the canvas: arm the long-press timer only
            // over a block (long-press on empty canvas stays a scroll/
            // marquee gesture, not a selection change).
            this._cancelLongPress();
            this.longPressFired = false;

            // Placement mode (touch palette flow): the armed type lands at
            // the tapped point — no selection/drag on this press.
            if (this.placementType) {
                const pos = this._pixelToGrid(e.clientX, e.clientY);
                const type = this.placementType;
                this.placementType = null;
                this._createBlockAt(type, pos.x, pos.y);
                this._setCanvasInteracting(false);
                e.preventDefault();
                return;
            }

            const pos = this._pixelToGrid(e.clientX, e.clientY);
            // The topmost visible block under the cursor (mirrors the
            // renderer's draw order — see _blockAt)
            const topmost = this._blockAt(pos.x, pos.y);

            // An active selection captures the press when the cursor lands
            // on empty canvas or on one of the selected blocks (inside the
            // selection's bounding box, no modifier key): the whole
            // selection is dragged. A press on a non-selected topmost block
            // selects and drags that block instead — the topmost element
            // under the cursor always wins.
            if (this.selectedIds.length &&
                !(e.shiftKey || e.ctrlKey || e.metaKey) &&
                (!topmost || this.selectedIds.includes(topmost.id))) {
                const bbox = this._selectionBBox();
                if (bbox && pos.x >= bbox.x && pos.y >= bbox.y &&
                    pos.x < bbox.x + bbox.width && pos.y < bbox.y + bbox.height) {
                    this.dragMode = 'pending';
                    this.pendingBlock = this.selectedBlock;
                    this.pendingToggle = false;
                    this.dragSelection = true;
                    this.dragStartX = e.clientX;
                    this.dragStartY = e.clientY;
                    // Anchor at the selection's top-left so the move delta is
                    // measured against the bbox (single and multi alike).
                    this.dragOffsetX = pos.x - bbox.x;
                    this.dragOffsetY = pos.y - bbox.y;
                    this.dragGridX = bbox.x;
                    this.dragGridY = bbox.y;
                    e.preventDefault();
                    return;
                }
            }

            if (topmost) {
                // Pending: becomes a move-drag if the pointer moves past a
                // threshold, or a select/toggle tap if it doesn't.
                const r = this._absoluteRect(topmost);
                this.dragMode = 'pending';
                this.pendingBlock = topmost;
                this.pendingToggle = e.shiftKey || e.ctrlKey || e.metaKey;
                this.dragStartX = e.clientX;
                this.dragStartY = e.clientY;
                this.dragOffsetX = pos.x - r.x;
                this.dragOffsetY = pos.y - r.y;
                this.dragGridX = r.x;
                this.dragGridY = r.y;
                // Touch has no Shift/Ctrl: a long-press on a block toggles
                // it into the multi-selection (issue #4).
                if (this.pointerType === 'touch') {
                    this._armLongPress(() => {
                        this.longPressFired = true;
                    });
                }
                e.preventDefault();
                return;
            }

            // Empty canvas: marquee (rubber-band) selection.
            // Shift = add to the current selection.
            const c = this._clientToContent(e.clientX, e.clientY);
            this.dragMode = 'marquee';
            this.marquee = { startX: c.x, startY: c.y, curX: c.x, curY: c.y, add: e.shiftKey };
            this._ensureMarqueeEl();
            e.preventDefault();
        },

        onCanvasPointerMove(e) {
            // Touch palette drag: track the finger on the canvas — the
            // preview follows and the drop-target box is highlighted
            // (mirrors the mouse onCanvasDragOver). The block is created
            // on release (_onGlobalPointerUp → _createBlockAt).
            if (this.dragMode === 'palette' && this.dragType) {
                const pos = this._pixelToGrid(e.clientX, e.clientY);
                this._showPreview(pos.x, pos.y);
                const d = this._blockDefaults(this.dragType);
                const container = this._findDropContainer(
                    pos.x + d.width / 2, pos.y + d.height / 2, null);
                this._updateDropTargetHighlight(container ? [container.id] : []);
                e.preventDefault();
                return;
            }

            if (this.dragMode === 'marquee' && this.marquee) {
                const c = this._clientToContent(e.clientX, e.clientY);
                this.marquee.curX = c.x;
                this.marquee.curY = c.y;
                if (Math.hypot(c.x - this.marquee.startX, c.y - this.marquee.startY)
                    > this._dragThreshold()) {
                    this._updateMarquee();
                }
                e.preventDefault();
                return;
            }

            if (this.dragMode === 'pending') {
                const dx = e.clientX - this.dragStartX;
                const dy = e.clientY - this.dragStartY;
                // A long-press already acted (touch multi-select): the press
                // is consumed, no move-drag from it.
                if (this.longPressFired) return;
                if (this.pendingBlock && !this.pendingToggle &&
                    Math.hypot(dx, dy) > this._dragThreshold()) {
                    // The pointer moved past the click threshold: start the
                    // move-drag
                    this.dragMode = 'move';
                    this.dragBlock = this.pendingBlock;

                    // A press captured inside an active selection drags the
                    // whole selection; otherwise dragging a block that is part
                    // of a multi-selection moves the whole selection.
                    this.dragGroup = this.dragSelection ||
                        (this.selectedIds.length > 1 &&
                         this.selectedIds.includes(this.dragBlock.id));
                    if (this.dragGroup) {
                        this.dragGroupOriginal = this.selectedBlocks.map(b => ({
                            id: b.id, x: b.x, y: b.y,
                        }));
                        // The group delta is measured against the selection's
                        // bounding box when the press was captured inside it,
                        // otherwise against the dragged block's absolute rect
                        // (the stored x/y may be relative to a container).
                        this.dragGroupAnchor = this.dragSelection
                            ? this._selectionBBox()
                            : this._absoluteRect(this.dragBlock);
                    } else {
                        // A plain drag does not select the block — the
                        // selection (and the properties panel) only changes
                        // on a click. The preview tracks the block's
                        // absolute rect (an attached header's effective
                        // geometry, todo-0007).
                        const preview = this._ensurePreviewEl();
                        if (preview) {
                            const r = this._absoluteRect(this.dragBlock);
                            preview.style.width = (r.width * this.charWidth) + 'px';
                            preview.style.height = (r.height * this.charHeight) + 'px';
                            preview.style.display = 'block';
                            this._showPreview(r.x, r.y);
                        }
                    }
                }
                return;
            }

            if (this.dragMode === 'move' && this.dragBlock) {
                const pos = this._pixelToGrid(e.clientX, e.clientY);
                // No layout-bounds clamping — blocks may be placed outside
                // the layout; only the canvas origin (0,0) is a hard limit.
                const gx = Math.max(0, pos.x - this.dragOffsetX);
                const gy = Math.max(0, pos.y - this.dragOffsetY);
                this.dragGridX = gx;
                this.dragGridY = gy;

                if (this.dragGroup) {
                    // Group move: shift every selected block by the same
                    // ABSOLUTE delta (measured against the drag anchor),
                    // clamped so no block crosses the canvas origin.
                    let dx = gx - this.dragGroupAnchor.x;
                    let dy = gy - this.dragGroupAnchor.y;
                    const rects = this.selectedBlocks.map(b => this._absoluteRect(b));
                    const minX = Math.min(...rects.map(r => r.x));
                    const minY = Math.min(...rects.map(r => r.y));
                    dx = Math.max(dx, -minX);
                    dy = Math.max(dy, -minY);
                    this.dragGroupDx = dx;
                    this.dragGroupDy = dy;
                    this._unclipAncestors();
                    this._applyGroupTransform(dx, dy);
                } else {
                    this._showPreview(gx, gy);
                }
                this._updateDropTargetHighlight();
                e.preventDefault();
                return;
            }

            if (this.dragMode === 'resize' && this.dragBlock) {
                const dx = e.clientX - this.resizeStartClientX;
                const dy = e.clientY - this.resizeStartClientY;
                // The dragged corner follows the mouse (snapped to a
                // half-cell); the opposite corner stays in place.
                const snapDx = Math.round((dx / this.charWidth) * 2) / 2;
                const snapDy = Math.round((dy / this.charHeight) * 2) / 2;

                let newX = this.resizeStartX;
                let newY = this.resizeStartY;
                let newW = this.resizeStartW;
                let newH = this.resizeStartH;
                switch (this.resizeCorner) {
                    case 'nw':
                        newX += snapDx; newY += snapDy;
                        newW -= snapDx; newH -= snapDy;
                        break;
                    case 'ne':
                        newY += snapDy;
                        newW += snapDx; newH -= snapDy;
                        break;
                    case 'sw':
                        newX += snapDx;
                        newW -= snapDx; newH += snapDy;
                        break;
                    default: // 'se'
                        newW += snapDx; newH += snapDy;
                        break;
                }

                let attached = null;
                if (this.resizeGroup) {
                    // Group resize: the bounding box grows/shrinks; per-block
                    // minimums and line thickness are applied on commit.
                    newW = Math.max(1, newW);
                    newH = Math.max(1, newH);
                } else {
                    // Lines are always 1 cell thick — the thin dimension is fixed
                    if (this.dragBlock.block_type === 'hline') newH = 1;
                    if (this.dragBlock.block_type === 'vline') newW = 1;

                    attached = this._attachedSide(this.dragBlock);
                    if (attached) {
                        // Attached chrome (0080): only the perpendicular
                        // dimension changes — the parallel one is the box's
                        // inner size and the position is pinned to the edge
                        // (mirrors what the commit stores).
                        if (attached === 'top' || attached === 'bottom') {
                            newW = this.resizeStartW;
                            newH = (this.resizeCorner === 'nw' || this.resizeCorner === 'ne')
                                ? this.resizeStartH - snapDy
                                : this.resizeStartH + snapDy;
                        } else {
                            newH = this.resizeStartH;
                            newW = (this.resizeCorner === 'ne' || this.resizeCorner === 'se')
                                ? this.resizeStartW + snapDx
                                : this.resizeStartW - snapDx;
                        }
                        newW = Math.max(1, newW);
                        newH = Math.max(1, newH);
                    } else {
                        // Clamp to minimum size only — blocks may extend beyond
                        // the layout bounds. Buttons support height 1 ([label]),
                        // text blocks and dividers shrink to 1×1 (they autosize
                        // to content). A box with attached chrome clamps to 4×4
                        // (0080) — the inner area keeps ≥ 2×2 for the bands.
                        const t = this.dragBlock.block_type;
                        const chrome = t === 'box' && this._hasAttachedChildren(this.dragBlock);
                        const minW = chrome ? 4 : (t === 'vline' || t === 'text' || t === 'divider') ? 1 : 2;
                        const minH = chrome ? 4 : (t === 'hline' || t === 'button' || t === 'text' || t === 'divider') ? 1 : 2;
                        newW = Math.max(minW, newW);
                        newH = Math.max(minH, newH);
                    }
                }

                // A size clamped to its minimum keeps the fixed corner in
                // place (the moving edge stops at the minimum distance).
                // The formula holds exactly even without clamping.
                if (this.resizeCorner === 'nw' || this.resizeCorner === 'sw') {
                    newX = this.resizeStartX + this.resizeStartW - newW;
                }
                if (this.resizeCorner === 'nw' || this.resizeCorner === 'ne') {
                    newY = this.resizeStartY + this.resizeStartH - newH;
                }
                // Attached chrome preview (0080): the edge anchored to the
                // box border stays pinned — the free edge carries the size.
                if (attached === 'top') {
                    newY = this.resizeStartY;
                } else if (attached === 'bottom') {
                    newY = this.resizeStartY + this.resizeStartH - newH;
                } else if (attached === 'left') {
                    newX = this.resizeStartX;
                } else if (attached === 'right') {
                    newX = this.resizeStartX + this.resizeStartW - newW;
                }
                // No block may cross the canvas origin (0,0) — the fixed
                // corner stays, the moving edge stops at the origin.
                if (newX < 0) {
                    newW = this.resizeStartX + this.resizeStartW;
                    newX = 0;
                }
                if (newY < 0) {
                    newH = this.resizeStartY + this.resizeStartH;
                    newY = 0;
                }

                this.resizePreviewX = newX;
                this.resizePreviewY = newY;
                this.resizePreviewW = newW;
                this.resizePreviewH = newH;

                // Update preview position and dimensions
                if (this.previewEl) {
                    this.previewEl.style.width = (newW * this.charWidth) + 'px';
                    this.previewEl.style.height = (newH * this.charHeight) + 'px';
                }
                this._showPreview(newX, newY);

                e.preventDefault();
                e.stopPropagation();
            }
        },

        // Live group-move feedback: shift the selected blocks' DOM overlays
        // by the drag delta (the real move is committed on mouseup).
        _applyGroupTransform(dx, dy) {
            const canvas = document.querySelector('.canvas-container');
            if (!canvas) return;
            const t = (dx === 0 && dy === 0)
                ? ''
                : 'translate(' + (dx * this.charWidth) + 'px, ' + (dy * this.charHeight) + 'px)';
            for (const id of this.selectedIds) {
                const el = canvas.querySelector('.block-preview[data-block-id="' + id + '"]');
                if (el) el.style.transform = t;
            }
            // The selection frame is positioned from the stored coordinates
            // (which only change on commit) — shift it by the same delta so
            // it follows the group.
            const sel = canvas.querySelector('.block-selection');
            if (sel) sel.style.transform = t;
        },

        // A container clips its children in a .block-clip wrapper — release
        // the clip on the selected blocks' ancestors while a group move is
        // in progress, so a block dragged across a container border stays
        // visible (the re-parenting itself happens on commit). Saves the
        // previous values for _restoreClipping.
        _unclipAncestors() {
            const canvas = document.querySelector('.canvas-container');
            if (!canvas) return;
            if (!this._unclippedAncestors) this._unclippedAncestors = new Map();
            for (const id of this.selectedIds) {
                const el = canvas.querySelector('.block-preview[data-block-id="' + id + '"]');
                if (!el) continue;
                let a = el.parentElement;
                while (a && a !== canvas) {
                    if (a.classList.contains('block-clip')) {
                        if (!this._unclippedAncestors.has(a)) {
                            this._unclippedAncestors.set(a, a.style.overflow);
                        }
                        a.style.overflow = 'visible';
                    }
                    a = a.parentElement;
                }
            }
        },

        _restoreClipping() {
            if (!this._unclippedAncestors) return;
            for (const [el, prev] of this._unclippedAncestors) {
                el.style.overflow = prev;
            }
            this._unclippedAncestors = null;
        },

        // ── Inline content editing (double-click a block) ─────

        get editOverlayStyle() {
            if (!this.editingBlock) return 'display:none';
            const pad = 16; // matches .render-wrapper padding
            const b = this.editingBlock;
            const r = this._absoluteRect(b);

            const MIN_W = 320;
            const MIN_H = 96;

            let w = Math.max(b.width * this.charWidth, MIN_W);
            let h = Math.max(b.height * this.charHeight, MIN_H);

            let left = pad + r.x * this.charWidth;
            let top = pad + r.y * this.charHeight;

            if (this.layoutWidth && this.charWidth) {
                const maxRight = pad + this.layoutWidth * this.charWidth;
                if (left + w > maxRight) left = maxRight - w;
            }
            if (this.layoutHeight && this.charHeight) {
                const maxBottom = pad + this.layoutHeight * this.charHeight;
                if (top + h > maxBottom) top = maxBottom - h;
            }
            left = Math.max(pad, left);
            top = Math.max(pad, top);

            return (
                `left:${left}px;` +
                `top:${top}px;` +
                `width:${w}px;` +
                `height:${h}px;`
            );
        },

        onCanvasDblClick(e) {
            if (e.target.closest('.resize-handle')) return;
            if (e.target.closest('.sel-resize')) return;
            if (e.target.closest('.grid-handle')) return;
            if (e.target.closest('.block-edit-overlay')) return;
            if (e.target.closest('.block-props')) return;

            const pos = this._pixelToGrid(e.clientX, e.clientY);
            // The topmost visible block under the cursor (same rule as
            // the click selection — see _blockAt)
            const block = this._blockAt(pos.x, pos.y);
            if (!block) return;

            // Clear move-drag state left over from the preceding presses
            this._clearDragState();
            this.startTextEdit(block);
            e.preventDefault();
        },

        // Whether a block's content is editable inline. Lines and grids
        // have no rendered content — the content editor stays closed
        // (todo-0001). Single source for dblclick and the Edit text button.
        canEditText(block) {
            if (!block) return false;
            return block.block_type !== 'hline'
                && block.block_type !== 'vline'
                && block.block_type !== 'grid';
        },

        // Open the inline content editor for a block — the shared path of
        // the canvas double-click and the properties panel's "Edit text"
        // button (issue #4: touch has no reliable double-click, so the
        // button is the primary entry point on mobile).
        startTextEdit(block) {
            if (!this.canEditText(block)) return;
            // Commit the in-progress edit before switching blocks
            if (this.editingBlock && this.editingBlock !== block) {
                this._commitEdit();
            }
            this.editingBlock = block;
            this.editText = block.content || '';
            this.$nextTick(() => {
                const ta = this.$refs.editInput;
                if (ta) {
                    ta.focus();
                    ta.select();
                }
            });
        },

        // The Edit text button: edit the current selection's primary block.
        editSelectedText() {
            if (!this.selectedBlock) return;
            this.startTextEdit(this.selectedBlock);
        },

        saveBlockContent() {
            this._commitEdit();
        },

        cancelBlockEdit() {
            this.editingBlock = null;
        },

        onEditKeydown(e) {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                this.saveBlockContent();
            } else if (e.key === 'Escape') {
                e.preventDefault();
                this.cancelBlockEdit();
            }
        },

        async _commitEdit() {
            const block = this.editingBlock;
            if (!block) return;
            const newContent = this.editText;
            this.editingBlock = null;
            if (newContent === block.content) return;

            try {
                // The update may re-size the block (text autosizes to its
                // content) — merge the stored result back.
                const updated = await this.store.updateBlock(block.id, { content: newContent });
                Object.assign(block, updated);
                await this.refreshRender();
            } catch (err) {
                // Reopen the editor so the user can retry
                console.error('Failed to save block content:', err);
                this.editingBlock = block;
                this.editText = newContent;
            }
        },

        async _commitBlockMove() {
            if (!this.dragBlock || this.dragGridX < 0) return;
            const block = this.dragBlock;
            const old = { x: block.x, y: block.y, parent_id: block.parent_id };

            // dragGridX/Y is the block's new ABSOLUTE (canvas) top-left.
            // The drop container is the innermost box whose absolute area
            // contains the block's center — excluding the block's own
            // subtree so a box cannot be dropped into itself (a cycle).
            const cx = this.dragGridX + block.width / 2;
            const cy = this.dragGridY + block.height / 2;
            const container = this._findDropContainer(
                cx, cy, this._subtreeIds(block.id)
            );

            let props;
            if (container) {
                // (Re-)parent into the box: convert to relative coordinates
                const rel = this._absToRel(this.dragGridX, this.dragGridY, container);
                props = { x: rel.x, y: rel.y, parent_id: container.id };
            } else if (block.parent_id) {
                // Dragged out of its container onto the canvas → back to root
                props = { x: this.dragGridX, y: this.dragGridY, parent_id: null };
            } else {
                props = { x: this.dragGridX, y: this.dragGridY };
            }

            try {
                const updated = await this.store.updateBlock(block.id, props);
                Object.assign(block, updated);
                await this.refreshRender();
            } catch (err) {
                // Rollback on error
                Object.assign(block, old);
                console.error('Failed to move block:', err);
            }
        },

        // Commit a group move: one batch update for all selected blocks,
        // so the whole move is a single undo step. Each block is judged by
        // its own center after the move (the single-block rule): dropped
        // into a box it becomes the box's child (relative coordinates),
        // dragged out of a container back onto the canvas it is un-parented.
        async _commitGroupMove() {
            const dx = this.dragGroupDx;
            const dy = this.dragGroupDy;
            if (!this.dragGroupOriginal || (dx === 0 && dy === 0)) return;

            // New ABSOLUTE top-left of every selected block after the move.
            const moved = this.dragGroupOriginal.map(o => {
                const b = this.blocks.find(bl => bl.id === o.id);
                const r = this._absoluteRect(b);
                return { id: o.id, block: b, absX: r.x + dx, absY: r.y + dy };
            });

            // Exclude every selected block's subtree so a box in the group
            // cannot be dropped into itself or its descendants (a cycle).
            const exclude = [...new Set(
                this.dragGroupOriginal.flatMap(o => this._subtreeIds(o.id))
            )];

            const inGroup = new Set(this.dragGroupOriginal.map(o => o.id));
            const updates = [];
            for (const m of moved) {
                const b = m.block;
                const parentInGroup = b.parent_id && inGroup.has(b.parent_id);
                if (parentInGroup) {
                    // The parent moves with the group and carries the block
                    // — its relative offset is unchanged, no update needed.
                    continue;
                }
                const container = this._findDropContainer(
                    m.absX + b.width / 2, m.absY + b.height / 2, exclude
                );
                if (container && !this._isInSubtree(b, container.id)) {
                    // (Re-)parent into the box: relative coordinates
                    const rel = this._absToRel(m.absX, m.absY, container);
                    updates.push({ id: m.id, x: rel.x, y: rel.y, parent_id: container.id });
                } else if (!container && b.parent_id) {
                    // Dragged out of its container onto the canvas → root
                    updates.push({ id: m.id, x: m.absX, y: m.absY, parent_id: null });
                } else {
                    // Same parent (or already inside the target box): a pure
                    // translation keeps the relative offset
                    updates.push({ id: m.id, x: b.x + dx, y: b.y + dy });
                }
            }

            try {
                const result = await this.store.batchBlocks({ update: updates });
                this._applyBatchResult(result);
                await this.refreshRender();
            } catch (err) {
                // The local state was not modified — drop the visual offset
                this._applyGroupTransform(0, 0);
                console.error('Failed to move blocks:', err);
            }
        },

        // Merge a batchBlocks result into the local block list.
        _applyBatchResult(result) {
            const byId = {};
            for (const b of (result.updated || [])) byId[b.id] = b;
            for (const b of this.blocks) {
                if (byId[b.id]) Object.assign(b, byId[b.id]);
            }
            for (const b of (result.created || [])) {
                b._seq = ++this._seqCounter;
                this.blocks.push(b);
            }
            // A batch may change `order` — restore the z-order list
            this._reorderBlocks();
        },

        async _commitBlockResize() {
            if (!this.dragBlock) return;

            // The preview rect is the final (clamped) position and size in
            // absolute (canvas) grid cells, but its moving edges can sit on
            // a half-cell (the drag snaps to 0.5). The fixed edges are exact
            // integers (startX/startW are), so keep them as-is and round
            // only the moving edge — rounding x and width independently
            // would shift the fixed corner by a cell.
            const corner = this.resizeCorner;
            let absX, absY, absW, absH;
            if (corner === 'nw' || corner === 'sw') {
                // Left edge moves; the right edge stays at startX + startW.
                const right = this.resizeStartX + this.resizeStartW;
                absX = Math.round(this.resizePreviewX);
                absW = right - absX;
            } else {
                // Right edge moves; the left edge stays at startX.
                absX = this.resizeStartX;
                absW = Math.round(this.resizePreviewX + this.resizePreviewW) - absX;
            }
            if (corner === 'nw' || corner === 'ne') {
                // Top edge moves; the bottom edge stays at startY + startH.
                const bottom = this.resizeStartY + this.resizeStartH;
                absY = Math.round(this.resizePreviewY);
                absH = bottom - absY;
            } else {
                // Bottom edge moves; the top edge stays at startY.
                absY = this.resizeStartY;
                absH = Math.round(this.resizePreviewY + this.resizePreviewH) - absY;
            }

            if (this.resizeGroup) {
                // Group resize: every selected block gets the bbox delta
                // (position + size), clamped to its own minimums (lines stay
                // 1 cell thick). One batch update = one undo step.
                const dX = absX - this.resizeStartX;
                const dY = absY - this.resizeStartY;
                const dW = absW - this.resizeStartW;
                const dH = absH - this.resizeStartH;
                if (dX === 0 && dY === 0 && dW === 0 && dH === 0) return;

                const inGroup = new Set(this.resizeOriginal.map(o => o.id));
                const updates = [];
                for (const o of this.resizeOriginal) {
                    const b = this.blocks.find(bl => bl.id === o.id);
                    if (!b) continue;
                    // Attached chrome (0080): transforming its saved coords
                    // with the bbox delta would detach it — it follows its
                    // box automatically through the anchor updates below.
                    if (this._attachedSide(b)) continue;
                    // A box with attached chrome clamps to 4×4 (inner area
                    // ≥ 2×2, task 0080); others keep the general minimums.
                    // Text blocks and dividers shrink to 1×1 (they autosize
                    // to content)
                    const hasChrome = b.block_type === 'box'
                        && this._hasAttachedChildren(b);
                    const minW = (b.block_type === 'vline' || b.block_type === 'text' || b.block_type === 'divider') ? 1 : 2;
                    const minH = (b.block_type === 'hline' || b.block_type === 'button' || b.block_type === 'text' || b.block_type === 'divider') ? 1 : 2;
                    // A child whose parent is also in the group is carried
                    // by it — applying the bbox delta to its saved
                    // (relative) coords as well would double the shift
                    // (0080 fix).
                    const parentInGroup = b.parent_id && inGroup.has(b.parent_id);
                    const x = parentInGroup ? o.x : o.x + dX;
                    const y = parentInGroup ? o.y : o.y + dY;
                    let w = Math.max(hasChrome ? 4 : minW, o.width + dW);
                    let h = Math.max(hasChrome ? 4 : minH, o.height + dH);
                    if (b.block_type === 'hline') h = 1;
                    if (b.block_type === 'vline') w = 1;
                    // Sticky attach: re-anchor the box's attached chrome to
                    // its new inner size (N/M = the box's saved deltas).
                    const anchored = hasChrome
                        ? this._anchorAttachedChildren(b, w, h, y - o.y, x - o.x)
                        : [];
                    if (x === o.x && y === o.y && w === o.width
                        && h === o.height && !anchored.length) continue;
                    updates.push({ id: o.id, x, y, width: w, height: h });
                    updates.push(...anchored);
                }
                if (!updates.length) return;

                try {
                    const result = await this.store.batchBlocks({ update: updates });
                    this._applyBatchResult(result);
                    await this.refreshRender();
                } catch (err) {
                    console.error('Failed to resize blocks:', err);
                }
                return;
            }

            const block = this.dragBlock;
            const old = { x: block.x, y: block.y, width: block.width, height: block.height };

            // Resizing attached chrome (0080) stores only the perpendicular
            // dimension — the parallel one is owned by the box's inner size
            // (effective geometry) and x/y stay pinned while attached, so
            // the block does not end up "inflated" after a later detach.
            const side = this._attachedSide(block);
            if (side) {
                const band = side === 'top' || side === 'bottom';
                const key = band ? 'height' : 'width';
                const value = Math.max(1, band ? absH : absW);
                if (value === block[key]) return;
                try {
                    const updated = await this.store.updateBlock(block.id, { [key]: value });
                    Object.assign(block, updated);
                    await this.refreshRender();
                } catch (err) {
                    Object.assign(block, old);
                    console.error('Failed to resize block:', err);
                }
                return;
            }

            // A box with attached chrome cannot shrink below 4×4 — the
            // inner area keeps ≥ 2×2 for the chrome bands (0080). The
            // fixed corner is preserved: only the moving edge stops.
            const hasChrome = block.block_type === 'box'
                && this._hasAttachedChildren(block);
            if (hasChrome && absW < 4) {
                if (corner === 'nw' || corner === 'sw') {
                    absX = this.resizeStartX + this.resizeStartW - 4;
                }
                absW = 4;
            }
            if (hasChrome && absH < 4) {
                if (corner === 'nw' || corner === 'ne') {
                    absY = this.resizeStartY + this.resizeStartH - 4;
                }
                absH = 4;
            }

            // A child keeps its parent — the new absolute position is
            // converted back to coordinates relative to it (a top/left
            // corner drag moves the block, so x/y may change too).
            let x = absX;
            let y = absY;
            if (block.parent_id) {
                const parent = this.blocks.find(b => b.id === block.parent_id);
                if (parent) {
                    const rel = this._absToRel(absX, absY, parent);
                    x = rel.x;
                    y = rel.y;
                }
            }

            // Sticky attach (0080): the box's attached chrome is re-anchored
            // to the new inner size in the same batch (one undo step).
            const anchored = hasChrome
                ? this._anchorAttachedChildren(block, absW, absH, y - old.y, x - old.x)
                : [];

            if (x === old.x && y === old.y && absW === old.width
                && absH === old.height && !anchored.length) {
                return; // No change
            }

            try {
                if (anchored.length) {
                    const result = await this.store.batchBlocks({
                        update: [
                            { id: block.id, x, y, width: absW, height: absH },
                            ...anchored,
                        ],
                    });
                    this._applyBatchResult(result);
                } else {
                    const updated = await this.store.updateBlock(block.id, {
                        x, y, width: absW, height: absH
                    });
                    Object.assign(block, updated);
                }
                await this.refreshRender();
            } catch (err) {
                Object.assign(block, old);
                console.error('Failed to resize block:', err);
            }
        },

        async fetchInfo() {
            const data = await this.store.info();
            this.blockTypes = data.block_types || [];
            this.borderStyles = data.border_styles || [];
        },

        _blockDefaults(type) {
            if (type === 'button') {
                // Button autosizes to its content (0060) — the size is
                // the label's fit size (the store recomputes it on create).
                const size = PGRenderer.buttonBlockSize('Button', 'solid');
                return { width: size[0], height: size[1], content: 'Button' };
            }
            if (type === 'hline') return { width: 20, height: 1, content: '' };
            if (type === 'vline') return { width: 1, height: 5, content: '' };
            // Divider (variant E): one line by default with the [divider]
            // label; the label grows it — the store autosizes on create,
            // grow-only.
            if (type === 'divider') return { width: 30, height: 1, content: '[divider]' };
            if (type === 'text') {
                // Text autosizes to its content — no border by default, the
                // size is the placeholder's fit size (the store recomputes
                // it on create).
                const size = PGRenderer.textBlockSize('[text]', 'none');
                return { width: size[0], height: size[1], content: '[text]', border_style: 'none' };
            }
            // Content (todo-0004): semantic default 40×10, empty content —
            // the renderer draws a lorem placeholder.
            if (type === 'content') return { width: 40, height: 10, content: '' };
            // Grid (todo-0005): partitions per meta.cols/rows; 24×8 gives
            // 3 columns × 8 cells, 2 rows × 4 cells.
            if (type === 'grid') return { width: 24, height: 8, content: '' };
            // Sidebar (todo-0009): 12×16 — a tall side column that reads as
            // an attached panel when dropped into a box (the renderer snaps
            // it to the nearest edge at the full inner height).
            if (type === 'sidebar') return { width: 12, height: 16, content: '[sidebar]' };
            return { width: 20, height: 3, content: `[${type}]` };
        },

        async fetchBlocks() {
            // Load all blocks for this layout
            const data = await this.store.load();
            // Blocks are nested in the layout response
            this.blocks = this._flattenBlocks(data.blocks || []);
            this.layoutWidth = data.width != null ? data.width : null;
            this.layoutHeight = data.height != null ? data.height : null;
            this._reorderBlocks();
        },

        _flattenBlocks(blocks) {
            // Pre-order traversal (parents before children). Every block
            // gets a monotonic _seq stamp — the document order the
            // renderer uses to break `order` ties (later in document
            // order renders on top).
            const flat = [];
            const walk = (list) => {
                for (const b of list) {
                    b._seq = ++this._seqCounter;
                    flat.push(b);
                    if (b.children) walk(b.children);
                }
            };
            walk(blocks);
            return flat;
        },

        _reorderBlocks() {
            // Sort blocks by order descending — highest order (top layer)
            // first. Ties: later in document order (_seq) first — the
            // renderer draws ties in document order (stable ascending
            // sort), so the last one is on top.
            this.blocks.sort((a, b) =>
                (b.order - a.order) || ((b._seq || 0) - (a._seq || 0)));
        },

        _containerTypes: ['box', 'grid'],

        get treeBlocks() {
            const childrenMap = {};
            const validIds = new Set(this.blocks.map(b => b.id));
            for (const b of this.blocks) {
                const pid = b.parent_id && validIds.has(b.parent_id) ? b.parent_id : '__root__';
                (childrenMap[pid] || (childrenMap[pid] = [])).push(b);
            }
            const sortSiblings = (list) =>
                list.sort((a, b) =>
                    (b.order - a.order) || ((b._seq || 0) - (a._seq || 0)));
            const result = [];
            const walk = (list, depth) => {
                sortSiblings(list);
                for (const b of list) {
                    b._depth = depth;
                    b._isContainer = this._containerTypes.includes(b.block_type);
                    result.push(b);
                    const kids = childrenMap[b.id];
                    if (kids) walk(kids, depth + 1);
                }
            };
            walk(childrenMap['__root__'] || [], 0);
            return result;
        },

        _siblingsOf(blockId) {
            const block = this.blocks.find(b => b.id === blockId);
            if (!block) return [];
            const pid = block.parent_id && this.blocks.some(b => b.id === block.parent_id)
                ? block.parent_id : null;
            return this.blocks.filter(b => {
                const bPid = b.parent_id && this.blocks.some(x => x.id === b.parent_id)
                    ? b.parent_id : null;
                return bPid === pid;
            }).sort((a, b) =>
                (b.order - a.order) || ((b._seq || 0) - (a._seq || 0)));
        },

        canMoveUp(blockId) {
            const sibs = this._siblingsOf(blockId);
            const idx = sibs.findIndex(b => b.id === blockId);
            return idx > 0;
        },

        canMoveDown(blockId) {
            const sibs = this._siblingsOf(blockId);
            const idx = sibs.findIndex(b => b.id === blockId);
            return idx >= 0 && idx < sibs.length - 1;
        },

        // Whether the renderer draws a block's children: everything
        // except lines/dividers/buttons (atomic elements) renders its
        // children — regardless of the parent's border: a borderless
        // container keeps the same 1-cell padding and inner clip as a
        // framed one. A child is clipped to the parent's inner area
        // (empty for w<3 or h<3 — the descent in _blockAt checks that).
        // Mirrors PseudoGraphicRenderer._render_block /
        // _render_children_in_container.
        _childrenRendered(b) {
            return b.block_type !== 'hline' && b.block_type !== 'vline' &&
                b.block_type !== 'button' && b.block_type !== 'divider';
        },

        // The topmost VISIBLE block at grid point (x, y) — or null.
        // Mirrors the renderer's draw order: root blocks are drawn in
        // ascending `order` and a child is drawn inside its parent (after
        // the parent's own content, clipped to the parent's inner area),
        // so a child is always on top of its ancestor and on top of every
        // root drawn below the ancestor. Ties in `order` resolve to the
        // later block in document order (_seq) — the renderer's stable
        // sort rule.
        _blockAt(x, y) {
            const covers = (b) => {
                const r = this._absoluteRect(b);
                return x >= r.x && y >= r.y &&
                    x < r.x + r.width && y < r.y + r.height;
            };
            const topmostOf = (list) => {
                let best = null;
                for (const b of list) {
                    if (!covers(b)) continue;
                    if (!best) { best = b; continue; }
                    if (b.order > best.order ||
                        (b.order === best.order &&
                         (b._seq || 0) > (best._seq || 0))) {
                        best = b;
                    }
                }
                return best;
            };

            const byId = new Set(this.blocks.map(b => b.id));
            let cur = topmostOf(this.blocks.filter(
                b => !b.parent_id || !byId.has(b.parent_id)));
            if (!cur) return null;

            // Descend while the point is inside the current block's inner
            // area and a child covers it — the child is drawn on top.
            for (;;) {
                if (!this._childrenRendered(cur)) break;
                const r = this._absoluteRect(cur);
                const inInner = x >= r.x + 1 && y >= r.y + 1 &&
                    x < r.x + cur.width - 1 && y < r.y + cur.height - 1;
                if (!inInner) break;
                const child = topmostOf(
                    this.blocks.filter(b => b.parent_id === cur.id));
                if (!child) break;
                cur = child;
            }
            return cur;
        },

        get maxOrder() {
            if (this.blocks.length === 0) return 0;
            return Math.max(...this.blocks.map(b => b.order));
        },

        async moveBlockOrder(blockId, delta) {
            const sibs = this._siblingsOf(blockId);
            const idx = sibs.findIndex(b => b.id === blockId);
            if (idx < 0) return;
            const target = delta > 0 ? idx - 1 : idx + 1;
            if (target < 0 || target >= sibs.length) return;

            const block = sibs[idx];
            const other = sibs[target];

            if (block.order === other.order) {
                await this._normalizeAndSwap(sibs, idx, target);
            } else {
                await this._swapOrders(block, other);
            }
        },

        async _normalizeAndSwap(sibs, idx, target) {
            const oldOrders = sibs.map(b => b.order);
            // Assign unique sequential order values matching current
            // effective sort order (sibs is sorted top-to-bottom).
            for (let i = 0; i < sibs.length; i++) {
                sibs[i].order = sibs.length - 1 - i;
            }
            // Swap the two adjacent entries.
            const tmp = sibs[idx].order;
            sibs[idx].order = sibs[target].order;
            sibs[target].order = tmp;

            const updates = sibs
                .map((b, i) => ({ id: b.id, order: b.order }))
                .filter((_, i) => sibs[i].order !== oldOrders[i]);

            try {
                if (updates.length === 1) {
                    await this.store.updateBlock(updates[0].id, { order: updates[0].order });
                } else {
                    await this.store.batchBlocks({ update: updates });
                }
                this._reorderBlocks();
                await this.refreshRender();
            } catch (err) {
                sibs.forEach((b, i) => { b.order = oldOrders[i]; });
                console.error('Failed to move block order:', err);
            }
        },

        async _swapOrders(block, other) {
            const blockOldOrder = block.order;
            const otherOldOrder = other.order;
            block.order = otherOldOrder;
            other.order = blockOldOrder;
            try {
                await this.store.updateBlock(block.id, { order: block.order });
                await this.store.updateBlock(other.id, { order: other.order });
                this._reorderBlocks();
                await this.refreshRender();
            } catch (err) {
                block.order = blockOldOrder;
                other.order = otherOldOrder;
                console.error('Failed to move block order:', err);
            }
        },

        // ── Selection (single + multi) ─────────────────────────

        selectBlock(blockId) {
            this.selectedIds = [blockId];
            this._markSelectedPreviews();
            this._autoOpenPropsSheet();
        },

        toggleSelect(blockId) {
            const i = this.selectedIds.indexOf(blockId);
            if (i === -1) this.selectedIds.push(blockId);
            else this.selectedIds.splice(i, 1);
            this._markSelectedPreviews();
            this._autoOpenPropsSheet();
        },

        clearSelection() {
            this.selectedIds = [];
            this._markSelectedPreviews();
            // The properties sheet needs a selection: with it gone, collapse
            // the sheet so the canvas owns the viewport again (Этап 2).
            if (this.mobileSheet === 'props') this.mobileSheet = null;
        },

        // Sidebar list item click: plain = select alone,
        // shift/ctrl = toggle in the multi-selection.
        onListItemClick(e, blockId) {
            if (e.shiftKey || e.ctrlKey || e.metaKey) this.toggleSelect(blockId);
            else this.selectBlock(blockId);
        },

        get selectedBlocks() {
            const sel = [];
            for (const id of this.selectedIds) {
                const b = this.blocks.find(bl => bl.id === id);
                if (b) sel.push(b);
            }
            return sel;
        },

        get selectedBlock() {
            return this.selectedBlocks[0] || null;
        },

        get isMultiSelect() {
            return this.selectedIds.length > 1;
        },

        // True while a move or resize drag is in progress — the
        // properties panel is hidden for the duration of the drag.
        get isDragging() {
            return this.dragMode === 'move' || this.dragMode === 'resize'
                || !!this.gridDrag;
        },

        // Panel header: the block type for a single selection,
        // the count for a multi-selection.
        get panelTitle() {
            const sel = this.selectedBlocks;
            if (sel.length === 1) return sel[0].block_type;
            if (sel.length > 1) return sel.length + ' selected';
            return '';
        },

        // The selection frame: the block itself for a single selection,
        // the bounding box of all selected blocks for a multi-selection.
        get selectionStyle() {
            const sel = this.selectedBlocks;
            if (!sel.length) return 'display:none';
            const pad = 16; // matches .render-wrapper padding
            // Absolute (canvas) coords — children carry relative coords
            const rects = sel.map(b => this._absoluteRect(b));
            const x = Math.min(...rects.map(r => r.x));
            const y = Math.min(...rects.map(r => r.y));
            const w = Math.max(...rects.map(r => r.x + r.width)) - x;
            const h = Math.max(...rects.map(r => r.y + r.height)) - y;
            const wPx = w * this.charWidth;
            const hPx = h * this.charHeight;
            // A small selection would be covered by its corner handles —
            // push them outward (CSS: --sel-ox/--sel-oy) so the block
            // itself stays visible between them.
            const ox = wPx < 3 * this.charWidth ? 12 : 0;
            const oy = hPx < 2 * this.charHeight ? 12 : 0;
            return (
                `left:${pad + x * this.charWidth}px;` +
                `top:${pad + y * this.charHeight}px;` +
                `width:${wPx}px;` +
                `height:${hPx}px;` +
                `--sel-ox:${ox}px;` +
                `--sel-oy:${oy}px;`
            );
        },

        // Grid partition handles (0067): for a SINGLE grid selection —
        // one handle per inner partition (eff_cols − 1 vertical,
        // eff_rows − 1 horizontal), positioned in px relative to the
        // selection frame (the block's own rect for a single selection).
        // Null otherwise — the handles are hidden.
        get gridHandles() {
            if (this.selectedIds.length !== 1) return null;
            const b = this.selectedBlock;
            if (!b || b.block_type !== 'grid') return null;
            // A legacy grid (no cols/rows in meta) renders no partitions
            // (0069) — no handles for it.
            if (!PGRenderer.gridHasStructure(b.meta || {})) return null;
            const framed = b.border_style !== 'none' && b.width >= 2 && b.height >= 2;
            const innerW = framed ? b.width - 2 : b.width;
            const innerH = framed ? b.height - 2 : b.height;
            if (innerW <= 0 || innerH <= 0) return null;
            const split = PGRenderer.gridSplit(b.meta || {}, innerW, innerH);
            const offX = framed ? 1 : 0;
            const offY = framed ? 1 : 0;
            const v = [];
            for (let i = 1; i < split.effCols; i++) {
                v.push({
                    i,
                    left: (offX + split.colX[i]) * this.charWidth,
                    top: offY * this.charHeight,
                    height: innerH * this.charHeight,
                });
            }
            const h = [];
            for (let j = 1; j < split.effRows; j++) {
                h.push({
                    j,
                    top: (offY + split.rowY[j]) * this.charHeight,
                    left: offX * this.charWidth,
                    width: innerW * this.charWidth,
                });
            }
            return { v, h };
        },

        // Position of the floating properties panel: next to the selection
        // (right side preferred, left as fallback, below as last resort)
        get propsPanelStyle() {
            const sel = this.selectedBlocks;
            if (!sel.length) return 'display:none';
            // On a phone the panel is a full-width bottom sheet positioned
            // entirely by CSS (Этап 2, issue #5) — emitting left/top/width
            // here would fight the stylesheet.
            if (this._isNarrow()) return '';
            const pad = 16; // matches .render-wrapper padding
            const container = document.querySelector('.canvas-container');
            const panelW = 264;
            // The panel's real height (head + actions + the open sections,
            // capped by the CSS max-height) — for the vertical clamp.
            const panelEl = document.querySelector('.block-props');
            const panelH = (panelEl && panelEl.offsetHeight) ? panelEl.offsetHeight : 360;

            // Absolute (canvas) coords — children carry relative coords
            const rects = sel.map(b => this._absoluteRect(b));
            const bx = Math.min(...rects.map(r => r.x));
            const by = Math.min(...rects.map(r => r.y));
            const bw = Math.max(...rects.map(r => r.x + r.width)) - bx;
            const bh = Math.max(...rects.map(r => r.y + r.height)) - by;

            const bxPx = pad + bx * this.charWidth;
            const byPx = pad + by * this.charHeight;
            const bwPx = bw * this.charWidth;
            const bhPx = bh * this.charHeight;

            let left, top;
            const rightSpace = container
                ? container.clientWidth + container.scrollLeft - (bxPx + bwPx)
                : Infinity;
            if (rightSpace >= panelW + 16) {
                left = bxPx + bwPx + 12;
                top = byPx;
            } else if (bxPx - panelW - 12 >= 8) {
                left = bxPx - panelW - 12;
                top = byPx;
            } else {
                left = Math.max(8, bxPx);
                top = byPx + bhPx + 12;
            }

            // Keep the panel inside the visible canvas area
            if (container) {
                const maxTop = container.clientHeight + container.scrollTop - panelH - 8;
                if (top > maxTop) top = Math.max(8, maxTop);
            }

            return `left:${left}px; top:${top}px; width:${panelW}px;`;
        },

        // Client-side block id for copies created before the store sees
        // them (full-state replace keeps client ids).
        _newBlockId() {
            if (typeof crypto !== "undefined" && crypto.randomUUID) {
                return crypto.randomUUID();
            }
            return "blk-" + Date.now() + "-" + Math.random().toString(36).slice(2, 10);
        },

        // Duplicate the selection: every selected block is copied with its
        // whole subtree (one-cell offset for the root of each tree). The
        // copies get client-generated ids and the operation goes through
        // replaceState — one undo step, and it works in both web and static
        // modes (batch create cannot reference ids of blocks created in the
        // same request). The copies become the new selection.
        async duplicateBlock() {
            const sel = this.selectedBlocks;
            if (!sel.length) return;

            const copies = buildDuplicates(
                this.blocks, this.selectedIds, this._newBlockId, this.maxOrder);
            if (!copies.length) return;

            for (const c of copies) c._seq = ++this._seqCounter;
            const blocks = this.blocks.concat(copies);
            await this.store.replaceState({
                width: this.layoutWidth,
                height: this.layoutHeight,
                blocks,
            });
            this.blocks = blocks;
            this._reorderBlocks();
            this.selectedIds = copies.map(b => b.id);
            await this.refreshRender();
        },

        // Delete the selection (one batch delete = one undo step).
        async deleteSelection() {
            const sel = this.selectedBlocks;
            if (!sel.length) return;
            const n = sel.length;
            if (!confirm(n > 1 ? 'Delete ' + n + ' blocks?' : 'Delete this block?')) return;

            const ids = sel.map(b => b.id);
            const result = await this.store.batchBlocks({ delete: ids });
            // Cascade: the store reports every removed id (the whole subtree
            // of each deleted container) — drop all of them locally.
            const removed = new Set(result.deleted || ids);
            this.blocks = this.blocks.filter(b => !removed.has(b.id));
            this.selectedIds = [];
            this._reorderBlocks();
            await this.refreshRender();
        },

        // Copy the selection (every selected block with all of its
        // descendants) to the clipboard as pseudo-graphic text anchored at
        // (0,0) — the text can be pasted anywhere.
        async copySelection() {
            const text = selectionToAscii(this.blocks, this.selectedIds);
            if (!text) return;
            await navigator.clipboard.writeText(text);
            const btn = document.querySelector('.block-props .copy-selection-btn');
            if (btn) {
                const orig = btn.textContent;
                btn.textContent = 'Copied!';
                setTimeout(() => btn.textContent = orig, 1500);
            }
        },

        // Nudge the selection by (dx, dy) grid cells (arrow keys).
        async _nudgeSelection(dx, dy) {
            const sel = this.selectedBlocks;
            if (!sel.length) return;
            // No block may cross the canvas origin (0,0) — clamp on the
            // ABSOLUTE position (children carry relative coords, but a
            // relative delta equals the absolute delta).
            const rects = sel.map(b => this._absoluteRect(b));
            const minX = Math.min(...rects.map(r => r.x));
            const minY = Math.min(...rects.map(r => r.y));
            dx = Math.max(dx, -minX);
            dy = Math.max(dy, -minY);
            if (dx === 0 && dy === 0) return;

            const updates = sel.map(b => ({ id: b.id, x: b.x + dx, y: b.y + dy }));
            try {
                // Coalescing key: a burst of nudges is one undo step
                const result = await this.store.batchBlocks({ update: updates }, 'nudge');
                this._applyBatchResult(result);
                await this.refreshRender();
            } catch (err) {
                console.error('Failed to move blocks:', err);
            }
        },

        // ── Properties panel (floating, next to selected block) ──
        // The panel body is generated from the declarative schema
        // (core/properties.js): sections = unique groups, controls per
        // kind. This part provides the reactive state the generated
        // markup binds to.

        // Sections for the primary selected block's type (a section is
        // visible if at least one of its properties applies to the type).
        // The floating panel keeps the primary properties only (style,
        // fill, alignment, arrows) — the rest live in the modal.
        get panelSections() {
            const b = this.selectedBlock;
            if (!b) return [];
            return PGProperties.sectionsForType(b.block_type, "primary");
        },

        // All sections (primary + secondary: Geometry, Text) for the
        // all-properties modal.
        get modalSections() {
            const b = this.selectedBlock;
            if (!b) return [];
            return PGProperties.sectionsForType(b.block_type);
        },

        // ── Property values (single + multi-selection) ──────────

        // The common value of a property across the selection — "" when
        // the values differ (mixed) or nothing is selected (the panel
        // shows the "—" placeholder for mixed).
        propValue(key) {
            const sel = this.selectedBlocks;
            if (!sel.length) return "";
            const prop = PGProperties.findProperty(key);
            if (!prop) return "";
            const first = PGProperties.readPropValue(sel[0], prop);
            const common = sel.every(b => PGProperties.readPropValue(b, prop) === first);
            return common && first != null ? first : "";
        },

        // True when the selection has 2+ blocks with differing values.
        isMixedProp(key) {
            const sel = this.selectedBlocks;
            if (sel.length < 2) return false;
            const prop = PGProperties.findProperty(key);
            if (!prop) return false;
            const first = PGProperties.readPropValue(sel[0], prop);
            return !sel.every(b => PGProperties.readPropValue(b, prop) === first);
        },

        // Segmented/charpicker button state: active when every selected
        // block already has that value (mixed → nothing highlighted).
        propActive(key, opt) {
            return !this.isMixedProp(key) && this.propValue(key) === opt;
        },

        // Button label for a segmented/charpicker option: a static icon
        // map or a type-dependent function (arrow glyphs differ for
        // hline/vline — the primary selected block's type).
        propIcon(prop, opt) {
            if (typeof prop.icons === "function") {
                const b = this.selectedBlock;
                return prop.icons(b ? b.block_type : null, opt) || opt;
            }
            return (prop.icons && prop.icons[opt]) || opt;
        },

        // Toggle (kind: "toggle"): the single button shows the CURRENT
        // state's icon — eye (text visible) / eye-off (hidden). The
        // options list for the button loop is [toggleOpt(prop)], so the
        // icon follows the value; a mixed selection reads as visible
        // (propValue "" → eye — the click hides all).
        toggleOpt(prop) {
            return this.propValue(prop.key) ? "eye-off" : "eye";
        },

        // The toggle button's title: the action it performs (Hide text /
        // Show text).
        toggleTitle(prop) {
            return this.propValue(prop.key) ? "Show text" : "Hide text";
        },

        // style-btn classes: the active state, plus for iconPrefix
        // properties (the Text row) the SVG-icon classes — the
        // `style-btn--<iconPrefix>-<opt>` class selects the CSS mask
        // (static/icons/<iconPrefix>-<opt>.svg, see editor.css). The
        // option text stays in the button as a fallback (hidden by CSS
        // only after _verifyAlignIcons flips `align-icons-ok`). A toggle
        // is active while the value is set (text hidden) — the opt
        // passed in is the state icon, so "eye-off" ⇔ active.
        styleBtnClasses(prop, opt) {
            const active = prop.kind === "toggle"
                ? !this.isMixedProp(prop.key) && opt === "eye-off"
                : this.propActive(prop.key, opt);
            const cls = { 'style-btn--active': active };
            if (prop.iconPrefix) {
                cls['style-btn--icon'] = true;
                cls['style-btn--' + prop.iconPrefix + '-' + opt] = true;
            }
            return cls;
        },

        // The mask image URL from a computed mask value
        // ('url("…")' → '…'); null when absent. The URL may itself
        // contain the OTHER quote type (a data: URI inlined with
        // single-quoted SVG attributes), so match the outer quoting:
        // double-quoted, then single-quoted, then unquoted.
        maskUrlFromComputed(mask) {
            if (!mask) return null;
            let m = mask.match(/url\("([^"]*)"\)/);
            if (m) return m[1];
            m = mask.match(/url\('([^']*)'\)/);
            if (m) return m[1];
            m = mask.match(/url\(([^)\s]+)\)/);
            return m ? m[1] : null;
        },

        // Verify the Align SVG icons (CSS mask, static/icons/) actually
        // load, then flip `align-icons-ok` on the editor root — the CSS
        // hides the fallback text and shows the masked ::before only
        // with that class. The mask URL is read from the computed
        // ::before of a throwaway button, so the CSS stays the single
        // source of the icon path (it resolves differently in the web
        // editor and the static file:// editor). If the image test
        // fails (restricted file:// subresource access, a missing
        // icons/ dir, an unsupported mask) the class is never set and
        // the buttons keep their option text.
        _verifyAlignIcons() {
            const probe = document.createElement("button");
            probe.className = "style-btn style-btn--icon style-btn--align-left";
            probe.style.display = "none";
            this.$el.appendChild(probe);
            const cs = getComputedStyle(probe, "::before");
            const mask = cs.maskImage || cs.webkitMaskImage || "";
            this.$el.removeChild(probe);
            const url = this.maskUrlFromComputed(mask);
            if (!url) return; // no mask rule — keep the text
            const img = new Image();
            img.onload = () => this.$el.classList.add("align-icons-ok");
            img.src = url;
        },

        // Apply a property value to the selection. Meta properties are
        // merged into each block's current meta (the API/store replace
        // the whole meta object on update); a null value clears the meta
        // key (back to the default). Single selection → one block update;
        // multi-selection → one batch update (one undo step).
        async applyPropValue(prop, value) {
            const sel = this.selectedBlocks;
            if (!sel.length) return;

            const makeProps = (b) => {
                if (!prop.meta) return { [prop.key]: value };
                const meta = Object.assign({}, b.meta || {});
                if (value == null) delete meta[prop.key];
                else meta[prop.key] = value;
                // Grid (0067): a cols/rows change reshapes the custom
                // widths — split the last column/row in half (a 1-cell
                // last one borrows from the nearest wider left neighbor)
                // or merge the last two; no custom widths → nothing.
                if ((prop.key === 'cols' || prop.key === 'rows')
                    && b.block_type === 'grid' && value != null) {
                    const wKey = prop.key === 'cols' ? 'col_widths' : 'row_heights';
                    const oldCount = PGRenderer.gridMetaInt(
                        b.meta || {}, prop.key, prop.key === 'cols' ? 3 : 2);
                    const reshaped = PGRenderer.gridReshapeWidths(
                        (b.meta || {})[wKey], oldCount, value);
                    if (reshaped) meta[wKey] = reshaped;
                    else delete meta[wKey];
                }
                // Grid (0069): the first cols/rows change of a legacy grid
                // (no valid cols/rows) materializes the structure — the
                // untouched axis is seeded to 1 (the legacy effective
                // size, what the panel shows), so the rendered grid
                // matches the panel (Cols 1→3 renders 3×1, not 3×2).
                if ((prop.key === 'cols' || prop.key === 'rows')
                    && b.block_type === 'grid' && value != null
                    && !PGRenderer.gridHasStructure(b.meta || {})) {
                    const other = prop.key === 'cols' ? 'rows' : 'cols';
                    if (PGRenderer.gridMetaInt(meta, other, 0) < 1) {
                        meta[other] = 1;
                    }
                }
                return { meta };
            };

            if (sel.length === 1) {
                const b = sel[0];
                const oldMeta = prop.meta ? Object.assign({}, b.meta || {}) : null;
                const oldValue = prop.meta ? undefined : b[prop.key];

                // A box size change through the panel keeps attached chrome
                // sticky and clamps the box to ≥ 4×4 (0080) — one batch,
                // one undo step (N = M = 0: the panel never moves the box).
                if (!prop.meta && (prop.key === 'width' || prop.key === 'height')
                    && b.block_type === 'box' && this._hasAttachedChildren(b)) {
                    const size = Math.max(4, value);
                    const newW = prop.key === 'width' ? size : b.width;
                    const newH = prop.key === 'height' ? size : b.height;
                    const updates = [
                        { id: b.id, [prop.key]: size },
                        ...this._anchorAttachedChildren(b, newW, newH, 0, 0),
                    ];
                    try {
                        const result = await this.store.batchBlocks({ update: updates });
                        this._applyBatchResult(result);
                        await this.refreshRender();
                    } catch (err) {
                        console.error('Failed to update block:', err);
                    }
                    return;
                }

                try {
                    const updated = await this.store.updateBlock(b.id, makeProps(b));
                    Object.assign(b, updated);
                    // The update may change `order` — restore the z-order
                    // list (sidebar order + hit-test tie-breaks)
                    this._reorderBlocks();
                    await this.refreshRender();
                } catch (err) {
                    if (prop.meta) b.meta = oldMeta;
                    else b[prop.key] = oldValue;
                    console.error('Failed to update block:', err);
                }
                return;
            }

            const byId = new Map(
                sel.map(b => [b.id, Object.assign({ id: b.id }, makeProps(b))])
            );
            // Sticky attach for box members of a multi-selection size
            // change (0080) — clamp 4 and the chrome anchors, see the
            // single-selection path above.
            if (!prop.meta && (prop.key === 'width' || prop.key === 'height')) {
                for (const b of sel) {
                    if (b.block_type !== 'box' || !this._hasAttachedChildren(b)) continue;
                    const size = Math.max(4, value);
                    byId.get(b.id)[prop.key] = size;
                    const newW = prop.key === 'width' ? size : b.width;
                    const newH = prop.key === 'height' ? size : b.height;
                    for (const cu of this._anchorAttachedChildren(b, newW, newH, 0, 0)) {
                        const target = byId.get(cu.id) || { id: cu.id };
                        target.x = cu.x;
                        target.y = cu.y;
                        byId.set(cu.id, target);
                    }
                }
            }
            const updates = [...byId.values()];
            try {
                const result = await this.store.batchBlocks({ update: updates });
                this._applyBatchResult(result);
                await this.refreshRender();
            } catch (err) {
                console.error('Failed to update blocks:', err);
            }
        },

        // ── All-properties modal (task 0054) ───────────────────

        // Open the modal (from the floating panel's Properties button).
        // The overlay is transparent to clicks (pointer-events: none), so
        // the canvas stays interactive: the selection can change while the
        // modal is open and its content updates in place (the sections
        // getters are reactive). Closing: Esc (first) or the × button.
        openPropsModal() {
            if (!this.selectedBlock) return;
            this.showPropsModal = true;
            this.$nextTick(() => {
                if (this.$refs.propsModalClose) this.$refs.propsModalClose.focus();
            });
        },

        closePropsModal() {
            if (!this.showPropsModal) return;
            this.showPropsModal = false;
            // Return the focus to the canvas so the shortcuts (Esc,
            // arrows, Delete) work right away
            this.$nextTick(() => {
                const canvas = document.querySelector('.canvas-container');
                if (canvas) canvas.focus();
            });
        },

        // ── Modal drag (by the header) ───────────────────────────

        // pointerdown on the modal header starts the drag (mouse and
        // touch — issue #4). The × button doesn't start one (it stays a
        // plain click). preventDefault stops text selection inside the
        // header and the browser's touch scrolling of the header area.
        startModalDrag(e) {
            if (e.pointerType === 'mouse' && e.button !== 0) return;
            if (e.target.closest('button')) return;
            const dialog = document.querySelector('.props-modal__dialog');
            if (!dialog) return;
            const rect = dialog.getBoundingClientRect();
            this.pointerType = e.pointerType || 'mouse';
            this._capturePointer(e);
            // On a phone the dialog is full-screen — dragging it is
            // pointless, so a press on the header starts a swipe-down-to-
            // close gesture instead (Этап 2, issue #5).
            if (this._isNarrow()) {
                this.modalSwipe = { startY: e.clientY };
                this.modalSwipeDy = 0;
                e.preventDefault();
                return;
            }
            this.modalDrag = { dx: e.clientX - rect.left, dy: e.clientY - rect.top };
            e.preventDefault();
        },

        // mousemove while dragging: move the dialog, clamped to the
        // viewport (8px margin) so it can't be lost off-screen.
        _moveModalDrag(e) {
            const dialog = document.querySelector('.props-modal__dialog');
            if (!dialog) return;
            const margin = 8;
            const maxX = Math.max(margin, window.innerWidth - dialog.offsetWidth - margin);
            const maxY = Math.max(margin, window.innerHeight - dialog.offsetHeight - margin);
            this.modalPos = {
                x: Math.min(Math.max(e.clientX - this.modalDrag.dx, margin), maxX),
                y: Math.min(Math.max(e.clientY - this.modalDrag.dy, margin), maxY),
            };
        },

        // Swipe-down on the header (narrow screens): track the downward
        // offset; the dialog follows the finger (translateY) so the gesture
        // is visible. Only the downward component counts — an upward drag
        // does nothing.
        _moveModalSwipe(e) {
            this.modalSwipeDy = Math.max(0, e.clientY - this.modalSwipe.startY);
        },

        // The dialog style: absolute left/top after the first drag
        // (before that — flex centering by the .props-modal container).
        // During a swipe-down the dialog follows the finger.
        get modalDialogStyle() {
            if (this.modalSwipe && this.modalSwipeDy > 0) {
                return { transform: 'translateY(' + this.modalSwipeDy + 'px)' };
            }
            // On a phone the dialog is full-screen (CSS); a position left
            // over from a desktop drag must not fight the stylesheet.
            if (this._isNarrow()) return {};
            if (!this.modalPos) return {};
            return {
                position: 'absolute',
                left: this.modalPos.x + 'px',
                top: this.modalPos.y + 'px',
            };
        },

        // ── Panel control handlers (bound by the generated markup) ──

        onPropNumber(prop, e) {
            const v = parseInt(e.target.value, 10);
            if (Number.isNaN(v)) {
                e.target.value = this.propValue(prop.key);
                return;
            }
            // No layout-bounds clamping — only the schema minimum
            const min = prop.min != null ? prop.min : 0;
            this.applyPropValue(prop, Math.max(min, v));
        },

        onPropText(prop, e) {
            this.applyPropValue(prop, e.target.value);
        },

        onPropSelect(prop, opt) {
            // A toggle flips the boolean: all selected blocks hidden →
            // show (null clears the meta key — the default is implicit);
            // visible or mixed → hide all.
            if (prop.kind === "toggle") {
                const sel = this.selectedBlocks;
                const allHidden = sel.length > 0 && sel.every(
                    b => PGProperties.readPropValue(b, prop) === true);
                this.applyPropValue(prop, allHidden ? null : true);
                return;
            }
            // The "none" option may be a display sentinel for the absent
            // value (fill/arrows): noneValue gives the stored value (null
            // clears the meta key). Omitted → "none" is stored as-is.
            if (opt === "none" && prop.noneValue !== undefined) {
                this.applyPropValue(prop, prop.noneValue);
                return;
            }
            // Picking the default value clears the meta key (clearDefault)
            // — the default is implicit (alignment properties). The
            // default may be type-specific (typeDefaults — e.g. a
            // divider's label is centered by default).
            if (prop.clearDefault) {
                const b = this.selectedBlock;
                const def = (prop.typeDefaults && b &&
                    prop.typeDefaults[b.block_type] != null)
                    ? prop.typeDefaults[b.block_type]
                    : prop.default;
                if (opt === def) {
                    this.applyPropValue(prop, null);
                    return;
                }
            }
            this.applyPropValue(prop, opt);
        },

        async refreshRender() {
            // Measure real character size and pass it to the store so overlays
            // use exact pixel dimensions instead of assuming 1em = font-size.
            if (!this.charWidth) {
                this._measureCharSize();
            }
            const cw = this.charWidth || 12;
            const ch = this.charHeight || 14.4;
            const data = await this.store.render(cw, ch);
            this.rawText = data.ascii;
            this.htmlPreview = data.html;
            // Re-bind resize handle listeners and the multi-selection
            // highlight after Alpine.js updates the DOM
            this.$nextTick(() => {
                this._bindResizeHandles();
                this._markSelectedPreviews();
                this._markHoverPreview();
            });
        },

        // Highlight the blocks that are part of the current selection
        // (the selection frame itself covers the group's bounding box).
        _markSelectedPreviews() {
            const canvas = document.querySelector('.canvas-container');
            if (!canvas) return;
            canvas.querySelectorAll('.block-preview').forEach(el => {
                el.classList.remove('block-preview--selected');
            });
            for (const id of this.selectedIds) {
                const el = canvas.querySelector('.block-preview[data-block-id="' + id + '"]');
                if (el) el.classList.add('block-preview--selected');
            }
        },

        // Hover highlight (elements tree): hovering a row outlines the
        // matching block on the canvas without selecting it. Diff-synced so
        // moving between adjacent rows leaves exactly one block outlined.
        _hoverPreviewEl(blockId) {
            if (!this._hasDom()) return null; // node tests run without a DOM
            const canvas = document.querySelector('.canvas-container');
            return canvas
                ? canvas.querySelector('.block-preview[data-block-id="' + blockId + '"]')
                : null;
        },

        // Row highlight entry points (issue #4): Pointer Events replace
        // @mouseenter/@mouseleave. A mouse pointer enters/leaves a row as
        // before; a touch device gets no hover at all — instead a tap on a
        // row outlines the block for a moment (the touch equivalent of the
        // hover highlight). Without this, the compatibility mouse events a
        // tap synthesizes would leave a sticky highlight on the canvas.
        onRowPointerEnter(e, blockId) {
            if (e.pointerType !== 'mouse') return;
            this._clearHoverTimer();
            this.setHover(blockId);
        },

        onRowPointerLeave(e, blockId) {
            if (e.pointerType !== 'mouse') return;
            this.clearHover(blockId);
        },

        onRowPointerDown(e, blockId) {
            if (e.pointerType === 'mouse') return;
            this.setHover(blockId);
            this._clearHoverTimer();
            this.hoverClearTimer = setTimeout(() => {
                this.hoverClearTimer = null;
                this.clearHover(blockId);
            }, 1200);
        },

        _clearHoverTimer() {
            if (this.hoverClearTimer) {
                clearTimeout(this.hoverClearTimer);
                this.hoverClearTimer = null;
            }
        },

        setHover(blockId) {
            if (this.hoveredBlockId === blockId) return;
            if (this.hoveredBlockId) {
                const prev = this._hoverPreviewEl(this.hoveredBlockId);
                if (prev) prev.classList.remove('block-preview--hover');
            }
            this.hoveredBlockId = blockId;
            if (blockId) {
                const el = this._hoverPreviewEl(blockId);
                if (el) el.classList.add('block-preview--hover');
            }
        },

        // Guard against the enter/leave event ordering when the cursor moves
        // directly between two adjacent rows: only clear if this row still
        // owns the highlight.
        clearHover(blockId) {
            if (blockId != null && this.hoveredBlockId !== blockId) return;
            this.setHover(null);
        },

        // Re-apply the hover outline after a re-render replaced the overlay
        // DOM (the hovered row is still under the cursor).
        _markHoverPreview() {
            if (!this.hoveredBlockId) return;
            const el = this._hoverPreviewEl(this.hoveredBlockId);
            if (el) el.classList.add('block-preview--hover');
        },

        async addBlock(type) {
            const maxOrder = this.blocks.length > 0
                ? Math.max(...this.blocks.map(b => b.order))
                : 0;
            const defaults = this._blockDefaults(type);
            const block = await this.store.createBlock({
                block_type: type,
                x: 1,
                y: 1,
                width: defaults.width,
                height: defaults.height,
                content: defaults.content,
                border_style: defaults.border_style || 'solid',
                order: maxOrder + 1
            });
            block._seq = ++this._seqCounter;
            this.blocks.push(block);
            this._reorderBlocks();
            await this.refreshRender();
        },

        async deleteBlock(blockId) {
            if (!confirm('Delete this block?')) return;
            await this.store.deleteBlock(blockId);
            // Cascade: the store removes the whole subtree, mirror it locally
            const removed = new Set(this._subtreeIds(blockId));
            this.blocks = this.blocks.filter(b => !removed.has(b.id));
            this.selectedIds = this.selectedIds.filter(id => !removed.has(id));
            this._reorderBlocks();
            await this.refreshRender();
        },

        // Clear the entire layout. Asks for confirmation before removing all
        // blocks. Works in both web mode (fetch store) and static mode (local
        // store) — both expose a clear() method.
        async clearLayout() {
            if (typeof this.store.clear !== 'function') return;
            if (!confirm('Clear the entire layout? All blocks will be removed.')) return;
            await this.store.clear();
            this.blocks = [];
            this.selectedIds = [];
            this.editingBlock = null;
            await this.refreshRender();
        },

        async syncFromRaw() {
            // In a full implementation, parse the raw text and update blocks
            // For now, just refresh from server
            await this.refreshRender();
        },

        async copyRaw() {
            await navigator.clipboard.writeText(this.rawText);
            const btn = document.querySelector('.copy-btn');
            if (btn) {
                // The header button carries the icon/label twins (Этап 2):
                // swap the label span only — overwriting the button's
                // textContent would destroy the structure and leave the
                // icon glyph visible on desktop.
                const label = btn.querySelector('.btn-label');
                const target = label || btn;
                const orig = target.textContent;
                target.textContent = 'Copied!';
                setTimeout(() => { target.textContent = orig; }, 1500);
            }
        },

        async exportAs(format) {
            const data = await this.store.export();

            const name = this.layoutId || 'layout';
            let content, filename, mime;

            switch (format) {
                case 'json':
                    content = JSON.stringify(data.json, null, 2);
                    filename = `${name}.json`;
                    mime = 'application/json';
                    break;
                case 'markdown':
                    content = data.markdown || '';
                    filename = `${name}.md`;
                    mime = 'text/markdown';
                    break;
                case 'ascii':
                    content = data.ascii || '';
                    filename = `${name}.txt`;
                    mime = 'text/plain';
                    break;
            }

            const blob = new Blob([content], { type: mime });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            a.click();
            URL.revokeObjectURL(url);
        },

        // ── Import from a JSON file ────────────────────────────

        // Triggered by the hidden file input's change event. Reads the
        // selected file and hands its text to _applyImport.
        onImportFile(e) {
            const input = e.target;
            const file = input.files && input.files[0];
            if (!file) return;
            const reader = new FileReader();
            reader.onload = () => {
                input.value = ''; // allow re-importing the same file
                this._applyImport(String(reader.result));
            };
            reader.onerror = () => {
                input.value = '';
                alert('Could not read the file.');
            };
            reader.readAsText(file);
        },

        // Parse the layout JSON and apply it. When the editor already has
        // blocks, ask whether to add the imported blocks on top or replace
        // everything. The whole operation goes through the store's
        // replaceState, so it is a single undo/redo step. The imported
        // blocks become the selection afterwards, so they can be moved or
        // edited right away (matters when adding to a non-empty layout).
        async _applyImport(text) {
            let json;
            try {
                json = JSON.parse(text);
            } catch (err) {
                alert('Not a valid JSON file: ' + err.message);
                return;
            }

            let parsed;
            try {
                parsed = parseLayoutJson(json);
            } catch (err) {
                alert(err.message);
                return;
            }
            if (parsed.blocks.length === 0) {
                alert('The file contains no blocks.');
                return;
            }

            let state;
            let imported;
            if (this.blocks.length > 0) {
                const add = confirm(
                    'The editor already contains blocks.\n\n' +
                    'OK — add the imported blocks to the current layout.\n' +
                    'Cancel — replace all content with the imported layout.'
                );
                if (add) {
                    imported = prepareImport(parsed.blocks, this.blocks, 'add');
                    const merged = this.blocks.concat(imported);
                    // Keep the current bounds — the file's blocks are just
                    // being added inside the existing layout.
                    state = { width: this.layoutWidth, height: this.layoutHeight, blocks: merged };
                } else {
                    imported = prepareImport(parsed.blocks, null, 'replace');
                    state = {
                        width: parsed.width,
                        height: parsed.height,
                        blocks: imported,
                    };
                }
            } else {
                imported = prepareImport(parsed.blocks, null, 'replace');
                state = {
                    width: parsed.width,
                    height: parsed.height,
                    blocks: imported,
                };
            }

            try {
                await this.store.replaceState(state);
                // The imported blocks become the selection. Set before the
                // sync: the re-render inside it highlights the selected
                // previews.
                this.selectedIds = imported.map(b => b.id);
                await this._syncStateFromStore();
            } catch (err) {
                console.error('Failed to import layout:', err);
                alert('Failed to import the layout: ' + err.message);
            }
        },

        // ── Import ASCII (paste pseudographics → blocks) ─────────
        async doImportAscii() {
            if (!this.asciiInput.trim()) return;
            const ascii = this.asciiInput;
            if (this.layoutId) {
                try {
                    const resp = await fetch(`/api/layouts/${this.layoutId}/import-ascii`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ ascii: ascii, mode: this.asciiMode }),
                    });
                    if (!resp.ok) {
                        const err = await resp.json().catch(() => ({}));
                        alert('Import failed: ' + (err.detail || resp.statusText));
                        return;
                    }
                    this.asciiImportOpen = false;
                    this.asciiInput = '';
                    await this._syncStateFromStore();
                } catch (err) {
                    console.error('ASCII import error:', err);
                    alert('ASCII import failed: ' + err.message);
                }
            } else {
                const parsed = parseAscii(ascii);
                if (!parsed.blocks.length) {
                    alert('No blocks detected in the pasted ASCII art.');
                    return;
                }
                const mode = this.asciiMode;
                let state;
                if (mode === 'add') {
                    const existing = await this.store.load();
                    const prepared = prepareImport(parsed.blocks, existing.blocks, 'add');
                    state = {
                        width: this.layoutWidth,
                        height: this.layoutHeight,
                        blocks: existing.blocks.concat(prepared),
                    };
                } else {
                    const prepared = prepareImport(parsed.blocks, null, 'replace');
                    state = {
                        width: parsed.width || this.layoutWidth,
                        height: parsed.height || this.layoutHeight,
                        blocks: prepared,
                    };
                }
                try {
                    await this.store.replaceState(state);
                    this.asciiImportOpen = false;
                    this.asciiInput = '';
                    await this._syncStateFromStore();
                } catch (err) {
                    console.error('ASCII import error:', err);
                    alert('ASCII import failed: ' + err.message);
                }
            }
        },
    };
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = {
        editorApp: editorApp,
        selectionToAscii: selectionToAscii,
        buildDuplicates: buildDuplicates,
        undoRedoAction: undoRedoAction,
        isTextEditingElement: isTextEditingElement,
        isTextEditingContext: isTextEditingContext,
        sheetSwitchPlan: sheetSwitchPlan,
    };
}
