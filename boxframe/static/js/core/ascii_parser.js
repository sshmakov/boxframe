/**
 * ASCII parser: reverse-renders pseudographic text into a flat block list.
 *
 * Accepts the output of the renderer and reconstructs a layout
 * (width, height, blocks) using hierarchical decomposition:
 *   1. Parse text → 2D char grid
 *   2. Detect rectangular outlines (closed box-drawing borders)
 *   3. Nest rectangles into a hierarchy
 *   4. Detect attached blocks (header/footer/sidebar)
 *   5. Classify block types by visual signature
 *   6. Extract content from interior areas
 *   7. Infer border_style from line characters
 *
 * Public entry point: parseAscii(text) → { width, height, blocks }
 *
 * Run with: node --test tests/js/
 */

(function (global) {
    "use strict";

    // ── Character sets (must mirror BORDERS in renderer.js) ──────────────

    var TL_CHARS = new Set("\u250C\u2554");
    var TR_CHARS = new Set("\u2510\u2557");
    var BL_CHARS = new Set("\u2514\u255A");
    var BR_CHARS = new Set("\u2518\u255D");

    var H_CHARS = new Set("\u2500\u2504\u2508\u2550");
    var V_CHARS = new Set("\u2502\u2506\u250A\u2551");

    var JUNCTION_CHARS = new Set(
        "\u251C\u2524\u252C\u2534\u253C\u2560\u2563\u2566\u2569\u256C" +
        "\u2564\u2565\u2567\u2568\u255E\u255F\u2561\u2562"
    );

    var H_SIDE_CHARS = new Set(
        "\u2500\u2504\u2508\u2550\u252C\u2534\u253C\u2566\u2569\u256C" +
        "\u2564\u2565\u2567\u2568\u251C\u2524"
    );

    var V_SIDE_CHARS = new Set(
        "\u2502\u2506\u250A\u2551\u251C\u2524\u253C\u2560\u2563\u256C" +
        "\u255E\u255F\u2561\u2562\u252C\u2534"
    );

    var STYLE_BY_H_CHAR = {
        "\u2500": "solid",
        "\u2504": "dashed",
        "\u2508": "dotted",
        "\u2550": "double"
    };

    var V_TO_H_STYLE = {
        "\u2502": "\u2500",
        "\u2506": "\u2504",
        "\u250A": "\u2508",
        "\u2551": "\u2550"
    };

    // Junctions indicating a horizontal attached line (header/footer)
    var _H_LEFT_JUNCTIONS = new Set("\u251C\u2560");
    var _H_RIGHT_JUNCTIONS = new Set("\u2524\u2563");
    // Junctions indicating a vertical attached line (sidebar)
    var _V_TOP_JUNCTIONS = new Set("\u252C\u2566");
    var _V_BOTTOM_JUNCTIONS = new Set("\u2534\u2569");

    // ── Helpers ──────────────────────────────────────────────────────────

    function newId() {
        if (global.crypto && global.crypto.randomUUID) {
            return global.crypto.randomUUID();
        }
        return "blk-" + Date.now() + "-" + Math.random().toString(36).slice(2, 10);
    }

    function makeRect(x, y, width, height, opts) {
        opts = opts || {};
        return {
            x: x,
            y: y,
            width: width,
            height: height,
            borderStyle: opts.borderStyle || "solid",
            parentIdx: opts.parentIdx != null ? opts.parentIdx : -1,
            blockType: opts.blockType || "box",
            content: opts.content || "",
            meta: opts.meta || {},
            attached: opts.attached || false,
            attachedSide: opts.attachedSide || ""
        };
    }

    function allIn(chars, allowed) {
        for (var i = 0; i < chars.length; i++) {
            if (chars[i] !== " " && !allowed.has(chars[i])) return false;
        }
        return true;
    }

    // ── Step 1: Grid parse ───────────────────────────────────────────────

    function textToGrid(text) {
        if (!text) return [];
        var lines = text.split("\n");
        var maxLen = 0;
        for (var i = 0; i < lines.length; i++) {
            if (lines[i].length > maxLen) maxLen = lines[i].length;
        }
        var grid = [];
        for (var i = 0; i < lines.length; i++) {
            var row = lines[i];
            while (row.length < maxLen) row += " ";
            grid.push(row.split(""));
        }
        return grid;
    }

    // ── Step 2: Rectangle outline detection ──────────────────────────────

    function detectRectangles(grid) {
        if (!grid || grid.length === 0) return [];
        var h = grid.length;
        var w = grid[0].length;
        var rects = [];

        for (var y0 = 0; y0 < h; y0++) {
            for (var x0 = 0; x0 < w; x0++) {
                if (!TL_CHARS.has(grid[y0][x0])) continue;

                var trPositions = scanSide(grid, y0, x0 + 1, w - 1,
                    H_SIDE_CHARS, TR_CHARS, true);
                var blPositions = scanSide(grid, x0, y0 + 1, h - 1,
                    V_SIDE_CHARS, BL_CHARS, false);

                for (var ti = 0; ti < trPositions.length; ti++) {
                    var x1 = trPositions[ti];
                    for (var bi = 0; bi < blPositions.length; bi++) {
                        var y1 = blPositions[bi];
                        if (!BR_CHARS.has(grid[y1][x1])) continue;
                        if (!verifySegment(grid, x1, y0 + 1, y1 - 1,
                            V_SIDE_CHARS, false)) continue;
                        if (!verifySegment(grid, x0 + 1, y1, x1 - 1,
                            H_SIDE_CHARS, true)) continue;
                        var style = inferBorderStyle(grid, x0, y0, x1, y1);
                        rects.push(makeRect(x0, y0, x1 - x0 + 1, y1 - y0 + 1, {
                            borderStyle: style
                        }));
                    }
                }
            }
        }
        return rects;
    }

    function scanSide(grid, fixed, start, end, validChars, targetChars, horizontal) {
        var positions = [];
        for (var i = start; i <= end; i++) {
            var ch = horizontal ? grid[fixed][i] : grid[i][fixed];
            if (targetChars.has(ch)) {
                positions.push(i);
            } else if (!validChars.has(ch)) {
                break;
            }
        }
        return positions;
    }

    function verifySegment(grid, start, fixed, end, validChars, horizontal) {
        if (start > end) return true;
        for (var i = start; i <= end; i++) {
            var ch = horizontal ? grid[fixed][i] : grid[i][fixed];
            if (!validChars.has(ch)) return false;
        }
        return true;
    }

    function inferBorderStyle(grid, x0, y0, x1, y1) {
        var counts = {};
        var x, y, ch;
        for (x = x0 + 1; x < x1; x++) {
            y = y0; ch = grid[y][x];
            if (H_CHARS.has(ch)) counts[ch] = (counts[ch] || 0) + 1;
            y = y1; ch = grid[y][x];
            if (H_CHARS.has(ch)) counts[ch] = (counts[ch] || 0) + 1;
        }
        for (y = y0 + 1; y < y1; y++) {
            x = x0; ch = grid[y][x];
            if (V_CHARS.has(ch)) counts[ch] = (counts[ch] || 0) + 1;
            x = x1; ch = grid[y][x];
            if (V_CHARS.has(ch)) counts[ch] = (counts[ch] || 0) + 1;
        }
        var styleCounts = {};
        for (var k in counts) {
            var style = STYLE_BY_H_CHAR[k];
            if (style) styleCounts[style] = (styleCounts[style] || 0) + counts[k];
        }
        if (Object.keys(styleCounts).length === 0) return "solid";
        var best = null, bestCount = -1;
        for (var s in styleCounts) {
            if (styleCounts[s] > bestCount) { bestCount = styleCounts[s]; best = s; }
        }
        return best || "solid";
    }

    // ── Step 3: Hierarchy nesting ────────────────────────────────────────

    function nestRectangles(rects) {
        rects.sort(function (a, b) {
            return (b.width * b.height) - (a.width * a.height);
        });
        for (var i = 0; i < rects.length; i++) {
            for (var j = 0; j < i; j++) {
                if (contains(rects[j], rects[i])) {
                    rects[i].parentIdx = j;
                    break;
                }
            }
        }
        return rects;
    }

    function contains(outer, inner) {
        return (
            inner.x >= outer.x + 1 &&
            inner.y >= outer.y + 1 &&
            inner.x + inner.width <= outer.x + outer.width - 1 &&
            inner.y + inner.height <= outer.y + outer.height - 1
        );
    }

    // ── Step 4: Attached detection ───────────────────────────────────────

    function detectAttached(rects) {
        for (var i = 0; i < rects.length; i++) {
            var r = rects[i];
            if (r.parentIdx < 0) continue;
            var parent = rects[r.parentIdx];
            var innerW = parent.width - 2;
            var innerH = parent.height - 2;
            var rx = r.x - parent.x - 1;
            var ry = r.y - parent.y - 1;

            if (ry < 0) {
                r.attached = true;
                r.attachedSide = "top";
                r.blockType = "header";
            } else if (ry + r.height > innerH) {
                r.attached = true;
                r.attachedSide = "bottom";
                r.blockType = "footer";
            } else if (rx < 0) {
                r.attached = true;
                r.attachedSide = "left";
                r.blockType = "sidebar";
            } else if (rx + r.width > innerW) {
                r.attached = true;
                r.attachedSide = "right";
                r.blockType = "sidebar";
            }
        }
        return rects;
    }

    // ── Step 5: Classification ───────────────────────────────────────────

    function classifyRectangles(grid, rects) {
        rects = detectAttached(rects);

        for (var i = 0; i < rects.length; i++) {
            var r = rects[i];
            if (r.attached) continue;
            if (r.blockType !== "box") continue;

            if (hasGridPartitions(grid, r)) {
                r.blockType = "grid";
                var dims = gridDims(grid, r);
                var sizes = gridCellSizes(grid, r);
                r.meta = { cols: dims[0], rows: dims[1] };
                if (sizes[0].length > 0 && sizes[0].length === dims[0]) r.meta.col_widths = sizes[0];
                if (sizes[1].length > 0 && sizes[1].length === dims[1]) r.meta.row_heights = sizes[1];
            } else if (isButtonByCentering(grid, r)) {
                r.blockType = "button";
            }
        }
        return rects;
    }

    function isButtonByCentering(grid, r) {
        var innerX0 = r.x + 1;
        var innerX1 = r.x + r.width - 1;
        var innerY0 = r.y + 1;
        var innerY1 = r.y + r.height - 1;
        var innerW = innerX1 - innerX0;
        if (innerW < 3) return false;

        var hasContent = false;
        for (var y = innerY0; y < innerY1; y++) {
            var row = grid[y].slice(innerX0, innerX1);
            var text = row.join("").trim();
            if (!text) continue;
            if (text.charAt(0) === "[") return false;
            hasContent = true;
            var first = 0;
            while (first < row.length && row[first] === " ") first++;
            var last = row.length - 1;
            while (last >= 0 && row[last] === " ") last--;
            var lead = first;
            var trail = row.length - 1 - last;
            if (Math.abs(lead - trail) > 1) return false;
        }
        return hasContent;
    }

    function hasGridPartitions(grid, r) {
        var x, y, ch;
        // Interior ┼/╬ → definitely grid
        for (y = r.y + 1; y < r.y + r.height - 1; y++) {
            for (x = r.x + 1; x < r.x + r.width - 1; x++) {
                ch = grid[y][x];
                if (ch === "\u253C" || ch === "\u256C") return true;
            }
        }
        // Count junctions on top border (┬) — multiple → grid
        var topJunctions = 0;
        for (x = r.x + 1; x < r.x + r.width - 1; x++) {
            ch = grid[r.y][x];
            if (ch === "\u252C" || ch === "\u2566") topJunctions++;
        }
        if (topJunctions > 1) return true;

        // Count junctions on left border (├) — multiple → grid
        var leftJunctions = 0;
        for (y = r.y + 1; y < r.y + r.height - 1; y++) {
            ch = grid[y][r.x];
            if (ch === "\u251C" || ch === "\u2560") leftJunctions++;
        }
        if (leftJunctions > 1) return true;

        // Single junction on both top AND left → grid
        if (topJunctions === 1 && leftJunctions === 1) return true;

        return false;
    }

    function gridDims(grid, r) {
        var vCount = 0;
        for (var x = r.x + 1; x < r.x + r.width - 1; x++) {
            var ch = grid[r.y][x];
            if (ch === "\u252C" || ch === "\u253C" || ch === "\u2566" || ch === "\u256C")
                vCount++;
        }
        var hCount = 0;
        for (var y = r.y + 1; y < r.y + r.height - 1; y++) {
            var ch = grid[y][r.x];
            if (ch === "\u251C" || ch === "\u253C" || ch === "\u2560" || ch === "\u256C")
                hCount++;
        }
        return [vCount + 1, hCount + 1];
    }

    // (impr. #6) col_widths / row_heights from junction positions
    function gridCellSizes(grid, r) {
        var leftX = r.x, rightX = r.x + r.width - 1;
        var topY = r.y, bottomY = r.y + r.height - 1;
        var innerW = r.width - 2, innerH = r.height - 2;
        var colX = [];
        for (var x = leftX + 1; x < rightX; x++) {
            var chT = grid[topY][x];
            if (chT === "\u252C" || chT === "\u253C" || chT === "\u2566" || chT === "\u256C")
                colX.push(x - (leftX + 1));
        }
        colX = Array.from(new Set(colX)).sort(function (a, b) { return a - b; });
        var colWidths = [];
        if (colX.length > 0) {
            var prevB = 0;
            for (var ci = 0; ci < colX.length; ci++) {
                var w = colX[ci] - prevB;
                if (w >= 1) colWidths.push(w);
                prevB = colX[ci];
            }
            var lastW = innerW - prevB;
            if (lastW >= 1) colWidths.push(lastW);
        }
        var rowY = [];
        for (var y = topY + 1; y < bottomY; y++) {
            var chL = grid[y][leftX];
            if (chL === "\u251C" || chL === "\u253C" || chL === "\u2560" || chL === "\u256C")
                rowY.push(y - (topY + 1));
        }
        rowY = Array.from(new Set(rowY)).sort(function (a, b) { return a - b; });
        var rowHeights = [];
        if (rowY.length > 0) {
            var prevR = 0;
            for (var ri = 0; ri < rowY.length; ri++) {
                var h = rowY[ri] - prevR;
                if (h >= 1) rowHeights.push(h);
                prevR = rowY[ri];
            }
            var lastH = innerH - prevR;
            if (lastH >= 1) rowHeights.push(lastH);
        }
        return [colWidths, rowHeights];
    }

    // ── Attached junction detection (header/footer/sidebar) ──────────────

    function detectAttachedJunctions(grid, rects) {
        var newChildren = [];

        for (var idx = 0; idx < rects.length; idx++) {
            var r = rects[idx];
            if (r.blockType !== "box") continue;
            if (r.width < 4 || r.height < 4) continue;

            var leftX = r.x;
            var rightX = r.x + r.width - 1;
            var topY = r.y;
            var bottomY = r.y + r.height - 1;
            var innerW = r.width - 2;

            // Horizontal attached lines (header/footer)
            for (var y = topY + 1; y < bottomY; y++) {
                var chLeft = grid[y][leftX];
                var chRight = grid[y][rightX];
                if (!_H_LEFT_JUNCTIONS.has(chLeft)) continue;
                if (!_H_RIGHT_JUNCTIONS.has(chRight)) continue;
                var seg = grid[y].slice(leftX + 1, rightX);
                if (!allIn(seg, H_CHARS)) continue;

                // Classify header vs footer by where content lives relative
                // to the junction line; position is only the fallback.
                var side, blockType;
                var innerX0 = leftX + 1, innerX1 = rightX;
                var anyAbove = false, anyBelow = false;
                for (var ay = topY + 1; ay < y; ay++) {
                    if (grid[ay].slice(innerX0, innerX1).some(function (c) { return c !== " "; })) { anyAbove = true; break; }
                }
                for (var by = y + 1; by < bottomY; by++) {
                    if (grid[by].slice(innerX0, innerX1).some(function (c) { return c !== " "; })) { anyBelow = true; break; }
                }
                if (anyAbove && !anyBelow) { side = "top"; blockType = "header"; }
                else if (anyBelow && !anyAbove) { side = "bottom"; blockType = "footer"; }
                else {
                    side = (y - topY) <= (bottomY - y) ? "top" : "bottom";
                    blockType = side === "top" ? "header" : "footer";
                }

                var childY = side === "top" ? topY + 1 : y + 1;
                var childH = (side === "top" ? y - topY - 1 : bottomY - y - 1) + 1;
                if (childH < 2) continue;

                newChildren.push(makeRect(r.x + 1, childY, innerW, childH, {
                    borderStyle: r.borderStyle,
                    parentIdx: idx,
                    blockType: blockType,
                    attached: true,
                    attachedSide: side
                }));
            }

            // Vertical attached lines (sidebar)
            for (var x = leftX + 1; x < rightX; x++) {
                var chTop = grid[topY][x];
                var chBottom = grid[bottomY][x];
                if (!_V_TOP_JUNCTIONS.has(chTop)) continue;
                if (!_V_BOTTOM_JUNCTIONS.has(chBottom)) continue;
                var colSlice = [];
                for (var ry = topY + 1; ry < bottomY; ry++) {
                    colSlice.push(grid[ry][x]);
                }
                if (!allIn(colSlice, V_CHARS)) continue;

                var cx, cw;
                if (x - leftX <= rightX - x) {
                    side = "left";
                    cx = leftX + 1;
                    cw = x - leftX - 1 + 1;
                } else {
                    side = "right";
                    cx = x + 1;
                    cw = rightX - x - 1 + 1;
                }
                if (cw < 1) continue;

                newChildren.push(makeRect(cx, topY + 1, cw, bottomY - topY - 1, {
                    borderStyle: r.borderStyle,
                    parentIdx: idx,
                    blockType: "sidebar",
                    attached: true,
                    attachedSide: side
                }));
            }
        }

        return rects.concat(newChildren);
    }

    // ── Step 6: Content extraction (impr. #1 align inferral) ────────────

    function inferAlignments(grid, r, attachedCells) {
        if (r.blockType === "grid" || r.blockType === "hline" || r.blockType === "vline") return;
        if (r.attached) return;
        if (!attachedCells) attachedCells = new Set();
        var innerX0 = r.x + 1, innerX1 = r.x + r.width - 1;
        var innerY0 = r.y + 1, innerY1 = r.y + r.height - 1;
        var innerW = innerX1 - innerX0;
        if (innerW < 2 || innerY0 >= innerY1) return;
        var rows = [];
        for (var y = innerY0; y < innerY1; y++) {
            var chars = [];
            for (var x = innerX0; x < innerX1; x++) {
                if (attachedCells.has(x + "," + y)) chars.push(" ");
                else chars.push(grid[y][x]);
            }
            rows.push(chars.join(""));
        }
        var contentRows = rows.filter(function (row) { return row.trim() !== ""; });
        if (contentRows.length > 0 && r.blockType !== "divider") {
            var votes = { left: 0, center: 0, right: 0 };
            for (var i = 0; i < contentRows.length; i++) {
                var row = contentRows[i], firstChar = 0, lastChar = -1;
                for (var c = 0; c < row.length; c++) if (row[c] !== " ") { firstChar = c; break; }
                for (var c2 = row.length - 1; c2 >= 0; c2--) if (row[c2] !== " ") { lastChar = c2; break; }
                var lead = firstChar, trail = innerW - 1 - lastChar;
                if (lead < 2 && trail >= 2) votes.left += 1;
                else if (trail < 2 && lead >= 2) votes.right += 1;
                else if (Math.abs(lead - trail) <= 1) votes.center += 1;
                else votes.left += 1;
            }
            var dominant = "left", best = -1;
            for (var k in votes) if (votes[k] > best) { best = votes[k]; dominant = k; }
            var threshold = Math.floor(contentRows.length / 2) + (contentRows.length % 2 ? 1 : 0);
            if (votes[dominant] >= threshold) r.meta.text_align = dominant;
        }
        if (rows.length > 0) {
            var blankTop = 0;
            for (var i2 = 0; i2 < rows.length; i2++) { if (rows[i2].trim() !== "") break; blankTop++; }
            var blankBottom = 0;
            for (var i3 = rows.length - 1; i3 >= 0; i3--) { if (rows[i3].trim() !== "") break; blankBottom++; }
            var contentH = rows.length - blankTop - blankBottom;
            if (contentH > 0) {
                if (blankTop <= 1 && blankBottom >= 2) r.meta.vertical_align = "top";
                else if (blankBottom <= 1 && blankTop >= 2) r.meta.vertical_align = "bottom";
                else if (Math.abs(blankTop - blankBottom) <= 1) r.meta.vertical_align = "middle";
                else r.meta.vertical_align = "top";
            }
        }
    }

    function extractContent(grid, rects) {
        // Build set of cells belonging to attached children (exclude from parent)
        var attachedCells = new Set();
        for (var i = 0; i < rects.length; i++) {
            var r = rects[i];
            if (!r.attached) continue;
            for (var ay = r.y; ay < r.y + r.height; ay++) {
                for (var ax = r.x; ax < r.x + r.width; ax++) {
                    attachedCells.add(ax + "," + ay);
                }
            }
        }

        for (var i = 0; i < rects.length; i++) {
            var r = rects[i];
            if (r.blockType === "grid") continue;

            var innerX0, innerX1, innerY0, innerY1;

            if (r.attached) {
                if (r.attachedSide === "left") {
                    innerX0 = r.x;
                    innerX1 = r.x + r.width - 1;
                } else if (r.attachedSide === "right") {
                    innerX0 = r.x + 1;
                    innerX1 = r.x + r.width;
                } else {
                    innerX0 = r.x;
                    innerX1 = r.x + r.width;
                }

                innerY0 = r.y;
                innerY1 = r.y + r.height;
                if (r.attachedSide === "top") {
                    innerY1 = r.y + r.height - 1;
                } else if (r.attachedSide === "bottom") {
                    innerY1 = r.y + r.height - 1;
                }
            } else {
                innerX0 = r.x + 1;
                innerY0 = r.y + 1;
                innerX1 = r.x + r.width - 1;
                innerY1 = r.y + r.height - 1;
            }

            if (innerX0 >= innerX1 || innerY0 >= innerY1) continue;

            var lines = [];
            for (var y = innerY0; y < innerY1; y++) {
                var rowChars = [];
                for (var x = innerX0; x < innerX1; x++) {
                    if (!r.attached && attachedCells.has(x + "," + y)) {
                        rowChars.push(" ");
                    } else {
                        rowChars.push(grid[y][x]);
                    }
                }
                lines.push(rowChars.join("").replace(/\s+$/, ""));
            }

            // Strip trailing empty lines
            while (lines.length > 0 && lines[lines.length - 1] === "") lines.pop();
            // Strip leading empty lines
            while (lines.length > 0 && lines[0].trim() === "") lines.shift();

            var content = lines.join("\n");

            // For centered types (button), strip padding
            if (r.blockType === "button") {
                content = content.split("\n").map(function (l) { return l.trim(); }).join("\n");
            }

            // For box parents, strip junction line artifacts
            if (!r.attached && content) {
                var filtered = content.split("\n").filter(function (l) {
                    var stripped = l.trim();
                    if (!stripped) return true;
                    for (var k = 0; k < stripped.length; k++) {
                        var c = stripped[k];
                        if (c !== " " && !H_CHARS.has(c) && !JUNCTION_CHARS.has(c)) {
                            return true;
                        }
                    }
                    return false;
                });
                content = filtered.join("\n");
            }

            r.content = content;
            inferAlignments(grid, r, attachedCells);
        }
    }

    // (impr. #7) arrow glyph maps for hline/vline end detection
    var HLINE_START_ARROW = { "\u25C0": "arrow", "\u25C1": "arrow-open", "\u25C6": "diamond", "\u25C7": "diamond-open", "\u25CF": "circle", "\u25CB": "circle-open" };
    var HLINE_END_ARROW = { "\u25B6": "arrow", "\u25B7": "arrow-open", "\u25C6": "diamond", "\u25C7": "diamond-open", "\u25CF": "circle", "\u25CB": "circle-open" };
    var VLINE_START_ARROW = { "\u25B2": "arrow", "\u25B3": "arrow-open", "\u25C6": "diamond", "\u25C7": "diamond-open", "\u25CF": "circle", "\u25CB": "circle-open" };
    var VLINE_END_ARROW = { "\u25BC": "arrow", "\u25BD": "arrow-open", "\u25C6": "diamond", "\u25C7": "diamond-open", "\u25CF": "circle", "\u25CB": "circle-open" };

    function arrowMetaForHline(grid, y, x0, x1) {
        var meta = {};
        var s = grid[y][x0], e = grid[y][x1];
        if (HLINE_START_ARROW.hasOwnProperty(s)) meta.arrow_start = HLINE_START_ARROW[s];
        if (HLINE_END_ARROW.hasOwnProperty(e)) meta.arrow_end = HLINE_END_ARROW[e];
        return meta;
    }

    function arrowMetaForVline(grid, x, y0, y1) {
        var meta = {};
        var s = grid[y0][x], e = grid[y1][x];
        if (VLINE_START_ARROW.hasOwnProperty(s)) meta.arrow_start = VLINE_START_ARROW[s];
        if (VLINE_END_ARROW.hasOwnProperty(e)) meta.arrow_end = VLINE_END_ARROW[e];
        return meta;
    }

    // ── Step 7: Lines, buttons, dividers and text ────────────────────────

    function detectLinesAndTexts(grid, rects) {
        var h = grid.length;
        var w = grid[0] ? grid[0].length : 0;

        // Build coverage set
        var covered = new Set();
        for (var i = 0; i < rects.length; i++) {
            var r = rects[i];
            for (var y = r.y; y < r.y + r.height; y++) {
                for (var x = r.x; x < r.x + r.width; x++) {
                    covered.add(x + "," + y);
                }
            }
        }

        var newRects = [];

        // ── Button h=1: detect [text] patterns ──
        for (var y = 0; y < h; y++) {
            var x = 0;
            while (x < w) {
                if (covered.has(x + "," + y)) { x++; continue; }
                if (grid[y][x] === "[") {
                    var close = findBracketClose(grid[y], x, w, covered, y);
                    if (close !== null) {
                        var label = grid[y].slice(x + 1, close).join("").trim();
                        var btnW = close - x + 1;
                        newRects.push(makeRect(x, y, btnW, 1, {
                            borderStyle: "solid",
                            blockType: "button",
                            content: label
                        }));
                        for (var cx = x; cx <= close; cx++) covered.add(cx + "," + y);
                        x = close + 1;
                        continue;
                    }
                }
                x++;
            }
        }

        // ── Horizontal lines and dividers (row scan) ──
        for (var y = 0; y < h; y++) {
            var x = 0;
            while (x < w) {
                if (covered.has(x + "," + y)
                    || (!H_CHARS.has(grid[y][x]) && !HLINE_START_ARROW.hasOwnProperty(grid[y][x]) && !HLINE_END_ARROW.hasOwnProperty(grid[y][x]))) { x++; continue; }
                var startX = x;
                var hasText = false;
                var textParts = [];
                while (x < w && !covered.has(x + "," + y)) {
                    var ch = grid[y][x];
                    if (H_CHARS.has(ch) || HLINE_START_ARROW.hasOwnProperty(ch) || HLINE_END_ARROW.hasOwnProperty(ch)) {
                        x++;
                    } else if (ch !== " " && x - startX >= 2) {
                        hasText = true;
                        textParts.push(ch);
                        x++;
                    } else {
                        break;
                    }
                }
                var segLen = x - startX;
                if (segLen >= 2) {
                    var style = dominantHStyle(grid, y, startX, x - 1);
                    var hArrow = arrowMetaForHline(grid, y, startX, x - 1);
                    if (hasText) {
                        newRects.push(makeRect(startX, y, segLen, 1, {
                            borderStyle: style,
                            blockType: "divider",
                            content: textParts.join(""),
                            meta: hArrow
                        }));
                    } else {
                        newRects.push(makeRect(startX, y, segLen, 1, {
                            borderStyle: style,
                            blockType: "hline",
                            meta: hArrow
                        }));
                    }
                    for (var cx = startX; cx < x; cx++) covered.add(cx + "," + y);
                }
            }
        }

        // ── Vertical lines ──
        for (var x = 0; x < w; x++) {
            var y = 0;
            while (y < h) {
                if (covered.has(x + "," + y)
                    || (!V_CHARS.has(grid[y][x]) && !VLINE_START_ARROW.hasOwnProperty(grid[y][x]) && !VLINE_END_ARROW.hasOwnProperty(grid[y][x]))) { y++; continue; }
                var startY = y;
                while (y < h && (V_CHARS.has(grid[y][x]) || VLINE_START_ARROW.hasOwnProperty(grid[y][x]) || VLINE_END_ARROW.hasOwnProperty(grid[y][x])) && !covered.has(x + "," + y)) y++;
                var lineLen = y - startY;
                if (lineLen >= 2) {
                    var vArrow = arrowMetaForVline(grid, x, startY, y - 1);
                    newRects.push(makeRect(x, startY, 1, lineLen, {
                        borderStyle: dominantVStyle(grid, x, startY, y - 1),
                        blockType: "vline",
                        meta: vArrow
                    }));
                    for (var cy = startY; cy < y; cy++) covered.add(x + "," + cy);
                }
            }
        }

        // ── Text blocks (remaining non-space content) ──
        var textBlocks = detectTextBlocks(grid, covered, h, w);
        for (var i = 0; i < textBlocks.length; i++) {
            newRects.push(textBlocks[i]);
        }

        return rects.concat(newRects);
    }

    function findBracketClose(row, openX, w, covered, y) {
        for (var x = openX + 1; x < w; x++) {
            if (covered.has(x + "," + y)) return null;
            if (row[x] === "]") return x;
            if (row[x] === " " && x - openX < 3) continue;
        }
        return null;
    }

    function dominantHStyle(grid, y, x0, x1) {
        var counts = {};
        for (var x = x0; x <= x1; x++) {
            var ch = grid[y][x];
            if (H_CHARS.has(ch)) counts[ch] = (counts[ch] || 0) + 1;
        }
        if (Object.keys(counts).length === 0) return "solid";
        var top = null, topCount = -1;
        for (var k in counts) {
            if (counts[k] > topCount) { topCount = counts[k]; top = k; }
        }
        return STYLE_BY_H_CHAR[top] || "solid";
    }

    function dominantVStyle(grid, x, y0, y1) {
        var counts = {};
        for (var y = y0; y <= y1; y++) {
            var ch = grid[y][x];
            if (V_CHARS.has(ch)) counts[ch] = (counts[ch] || 0) + 1;
        }
        if (Object.keys(counts).length === 0) return "solid";
        var top = null, topCount = -1;
        for (var k in counts) {
            if (counts[k] > topCount) { topCount = counts[k]; top = k; }
        }
        var hChar = V_TO_H_STYLE[top] || "\u2500";
        return STYLE_BY_H_CHAR[hChar] || "solid";
    }

    function detectTextBlocks(grid, covered, h, w) {
        var visited = new Set();
        var blocks = [];

        for (var y = 0; y < h; y++) {
            for (var x = 0; x < w; x++) {
                if (covered.has(x + "," + y) || visited.has(x + "," + y)) continue;
                if (grid[y][x] === " ") continue;
                var textRect = growTextBlock(grid, x, y, covered, visited);
                if (textRect) blocks.push(textRect);
            }
        }
        return blocks;
    }

    function growTextBlock(grid, x, y, covered, visited) {
        var h = grid.length;
        var w = grid[0] ? grid[0].length : 0;

        var minX = x, maxX = x;
        var maxY = y;

        // Extend horizontally on same row
        while (minX > 0 && grid[y][minX - 1] !== " " && !covered.has((minX - 1) + "," + y)) {
            minX--;
        }
        while (maxX < w - 1 && grid[y][maxX + 1] !== " " && !covered.has((maxX + 1) + "," + y)) {
            maxX++;
        }

        // Extend downward (rows with text in similar x-range)
        var ny = y + 1;
        while (ny < h) {
            var rowHasText = false;
            var rowMin = w, rowMax = -1;
            for (var cx = minX; cx <= maxX; cx++) {
                if (grid[ny][cx] !== " " && !covered.has(cx + "," + ny)) {
                    rowHasText = true;
                    if (cx < rowMin) rowMin = cx;
                    if (cx > rowMax) rowMax = cx;
                }
            }
            if (!rowHasText) break;
            if (rowMin < minX) minX = rowMin;
            if (rowMax > maxX) maxX = rowMax;
            maxY = ny;
            ny++;
        }

        // Mark visited
        for (var ry = y; ry <= maxY; ry++) {
            for (var rx = minX; rx <= maxX; rx++) {
                if (grid[ry][rx] !== " " && !covered.has(rx + "," + ry)) {
                    visited.add(rx + "," + ry);
                }
            }
        }

        var width = maxX - minX + 1;
        var height = maxY - y + 1;
        if (width < 1 || height < 1) return null;

        // Extract content
        var lines = [];
        for (var ry = y; ry <= maxY; ry++) {
            var line = grid[ry].slice(minX, maxX + 1).join("").replace(/\s+$/, "");
            lines.push(line);
        }
        while (lines.length > 0 && lines[lines.length - 1] === "") lines.pop();

        return makeRect(minX, y, width, height, {
            borderStyle: "none",
            blockType: "text",
            content: lines.join("\n")
        });
    }

    // ── Output: convert Rects to block dicts ─────────────────────────────

    function rectsToBlocks(rects) {
        var idMap = [];
        for (var i = 0; i < rects.length; i++) {
            idMap.push(newId());
        }

        var blocks = [];
        for (var i = 0; i < rects.length; i++) {
            var r = rects[i];
            var parentId = null;
            if (r.parentIdx >= 0 && r.parentIdx < idMap.length) {
                parentId = idMap[r.parentIdx];
            }

            var x = r.x, y = r.y;
            if (r.parentIdx >= 0) {
                var parent = rects[r.parentIdx];
                if (r.attached) {
                    var innerW = parent.width - 2;
                    var innerH = parent.height - 2;
                    if (r.attachedSide === "top") {
                        x = 0; y = -1;
                    } else if (r.attachedSide === "bottom") {
                        x = 0; y = innerH - r.height + 1;
                    } else if (r.attachedSide === "left") {
                        x = -1; y = 0;
                    } else if (r.attachedSide === "right") {
                        x = innerW - r.width + 1; y = 0;
                    }
                } else {
                    x = r.x - parent.x - 1;
                    y = r.y - parent.y - 1;
                }
            }

            var w = r.width, ht = r.height;
            if (r.attached && r.parentIdx >= 0) {
                var parent = rects[r.parentIdx];
                if (r.attachedSide === "top" || r.attachedSide === "bottom") {
                    w = parent.width - 2;
                } else if (r.attachedSide === "left" || r.attachedSide === "right") {
                    ht = parent.height - 2;
                }
            }

            blocks.push({
                id: idMap[i],
                block_type: r.blockType,
                x: x,
                y: y,
                width: w,
                height: ht,
                content: r.content,
                border_style: r.borderStyle,
                meta: r.meta,
                parent_id: parentId,
                order: i
            });
        }
        return blocks;
    }

    // ── Public entry point ───────────────────────────────────────────────

    function parseAscii(text) {
        if (!text || !text.trim()) {
            return { width: 0, height: 0, blocks: [] };
        }

        var grid = textToGrid(text);
        var height = grid.length;
        var width = 0;
        for (var i = 0; i < grid.length; i++) {
            if (grid[i].length > width) width = grid[i].length;
        }

        var rects = detectRectangles(grid);
        rects = nestRectangles(rects);
        rects = classifyRectangles(grid, rects);
        rects = detectAttachedJunctions(grid, rects);
        extractContent(grid, rects);
        rects = detectLinesAndTexts(grid, rects);

        return { width: width, height: height, blocks: rectsToBlocks(rects) };
    }

    // ── Export ───────────────────────────────────────────────────────────

    if (typeof module !== "undefined" && module.exports) {
        module.exports = { parseAscii: parseAscii };
    }

    if (typeof global !== "undefined") {
        global.parseAscii = parseAscii;
    }

})(typeof globalThis !== "undefined" ? globalThis : typeof window !== "undefined" ? window : this);
