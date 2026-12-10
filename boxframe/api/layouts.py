"""
Layout API routes.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from boxframe.database import get_db
from boxframe.services.layout_service import LayoutService
from boxframe.services.renderer import PseudoGraphicRenderer

router = APIRouter(prefix="/api/layouts", tags=["layouts"])


# ── Pydantic schemas ──────────────────────────────────────

class BlockOut(BaseModel):
    id: str
    block_type: str
    x: int
    y: int
    width: int
    height: int
    content: str
    border_style: str
    parent_id: str | None
    meta: dict
    order: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class LayoutCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    # Optional: a layout may have a width, a height, both, or neither.
    # No upper limit: a set dimension is a visual bounds line in the
    # editor — blocks may be placed outside it, it is not a constraint.
    width: int | None = Field(default=None, ge=1)
    height: int | None = Field(default=None, ge=1)


class LayoutUpdate(BaseModel):
    name: str | None = None
    width: int | None = None
    height: int | None = None


class LayoutDuplicate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)


class LayoutsMove(BaseModel):
    layout_ids: list[str] = Field(..., min_length=1)
    target_project_id: str


class LayoutOut(BaseModel):
    id: str
    project_id: str
    name: str
    width: int | None = None
    height: int | None = None
    blocks: list[BlockOut] = []
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class BlockCreate(BaseModel):
    block_type: str = Field(..., description="Type of block (box, button, input, etc.)")
    x: int = 0
    y: int = 0
    width: int = 20
    height: int = 3
    content: str = ""
    # Optional: None → the type-specific default (text: "none", else "solid").
    # For text blocks width/height are recomputed from the content (autosize).
    border_style: str | None = None
    parent_id: str | None = None
    meta: dict = {}
    order: int = 0


class BlockUpdate(BaseModel):
    block_type: str | None = None
    x: int | None = None
    y: int | None = None
    width: int | None = None
    height: int | None = None
    content: str | None = None
    border_style: str | None = None
    parent_id: str | None = None
    meta: dict | None = None
    order: int | None = None


class BlockIn(BaseModel):
    """A block in a full-state replace payload.

    id is optional: given ids are preserved (undo/redo restores the same
    block identity), missing ids are generated server-side.
    """

    id: str | None = None
    block_type: str = "box"
    x: int = 0
    y: int = 0
    width: int = 20
    height: int = 3
    content: str = ""
    border_style: str | None = None
    parent_id: str | None = None
    meta: dict = {}
    order: int = 0


class BlocksReplace(BaseModel):
    blocks: list[BlockIn]


class BatchBlockCreate(BaseModel):
    block_type: str = "box"
    x: int = 0
    y: int = 0
    width: int = 20
    height: int = 3
    content: str = ""
    # Optional: None → the type-specific default (text: "none", else "solid")
    border_style: str | None = None
    parent_id: str | None = None
    meta: dict = {}
    order: int = 0


class BatchBlockUpdate(BaseModel):
    id: str
    block_type: str | None = None
    x: int | None = None
    y: int | None = None
    width: int | None = None
    height: int | None = None
    content: str | None = None
    border_style: str | None = None
    parent_id: str | None = None
    meta: dict | None = None
    order: int | None = None


class BlocksBatch(BaseModel):
    create: list[BatchBlockCreate] = []
    update: list[BatchBlockUpdate] = []
    delete: list[str] = []


class BlocksBatchOut(BaseModel):
    created: list[BlockOut] = []
    updated: list[BlockOut] = []
    deleted: list[str] = []


class RenderOut(BaseModel):
    ascii: str
    html: str | None = None


class ExportOut(BaseModel):
    layout_json: dict | None = None
    markdown: str | None = None
    ascii: str | None = None


# ── Layout CRUD ───────────────────────────────────────────

@router.post("/{project_id}/layouts", response_model=LayoutOut)
async def create_layout(project_id: str, data: LayoutCreate, db: AsyncSession = Depends(get_db)):
    service = LayoutService(db)
    layout = await service.create_layout(project_id, data.name, data.width, data.height)
    return layout


@router.get("/{layout_id}", response_model=LayoutOut)
async def get_layout(layout_id: str, db: AsyncSession = Depends(get_db)):
    service = LayoutService(db)
    layout = await service.get_layout(layout_id)
    if not layout:
        raise HTTPException(status_code=404, detail="Layout not found")
    return layout


@router.delete("/{layout_id}")
async def delete_layout(layout_id: str, db: AsyncSession = Depends(get_db)):
    service = LayoutService(db)
    layout = await service.get_layout(layout_id)
    if not layout:
        raise HTTPException(status_code=404, detail="Layout not found")
    await service.delete_layout(layout_id)
    return {"ok": True}


@router.put("/{layout_id}", response_model=LayoutOut)
async def rename_layout(layout_id: str, data: LayoutUpdate, db: AsyncSession = Depends(get_db)):
    service = LayoutService(db)
    if not data.name:
        raise HTTPException(status_code=400, detail="Name is required")
    layout = await service.rename_layout(layout_id, data.name)
    if not layout:
        raise HTTPException(status_code=404, detail="Layout not found")
    return layout


@router.post("/{layout_id}/duplicate", response_model=LayoutOut)
async def duplicate_layout(layout_id: str, data: LayoutDuplicate, db: AsyncSession = Depends(get_db)):
    service = LayoutService(db)
    new_layout = await service.duplicate_layout(layout_id, data.name)
    if not new_layout:
        raise HTTPException(status_code=404, detail="Layout not found")
    return new_layout


@router.post("/move")
async def move_layouts(data: LayoutsMove, db: AsyncSession = Depends(get_db)):
    service = LayoutService(db)
    try:
        moved = await service.move_layouts(data.layout_ids, data.target_project_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"ok": True, "moved": moved}


# ── Block CRUD ────────────────────────────────────────────

@router.post("/{layout_id}/blocks", response_model=BlockOut)
async def create_block(layout_id: str, data: BlockCreate, db: AsyncSession = Depends(get_db)):
    service = LayoutService(db)
    try:
        block = await service.create_block(
            layout_id=layout_id,
            block_type=data.block_type,
            x=data.x,
            y=data.y,
            width=data.width,
            height=data.height,
            content=data.content,
            border_style=data.border_style,
            parent_id=data.parent_id,
            meta=data.meta,
            order=data.order,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return block


@router.put("/{layout_id}/blocks/{block_id}", response_model=BlockOut)
async def update_block(layout_id: str, block_id: str, data: BlockUpdate, db: AsyncSession = Depends(get_db)):
    service = LayoutService(db)
    block = await service.get_block(block_id)
    if not block or block.layout_id != layout_id:
        raise HTTPException(status_code=404, detail="Block not found")

    update_data = data.model_dump(exclude_none=True)
    # parent_id may be explicitly null (drag a block out of its container) —
    # exclude_none would drop it, so restore it when the client set the field.
    if "parent_id" in data.model_fields_set:
        update_data["parent_id"] = data.parent_id
    if not update_data:
        return block

    try:
        updated = await service.update_block(block_id, **update_data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return updated


@router.delete("/{layout_id}/blocks/{block_id}")
async def delete_block(layout_id: str, block_id: str, db: AsyncSession = Depends(get_db)):
    service = LayoutService(db)
    block = await service.get_block(block_id)
    if not block or block.layout_id != layout_id:
        raise HTTPException(status_code=404, detail="Block not found")
    await service.delete_block(block_id)
    return {"ok": True}


@router.delete("/{layout_id}/blocks")
async def clear_layout_blocks(layout_id: str, db: AsyncSession = Depends(get_db)):
    """Remove all blocks from a layout (the layout itself is kept)."""
    service = LayoutService(db)
    layout = await service.get_layout(layout_id)
    if not layout:
        raise HTTPException(status_code=404, detail="Layout not found")
    deleted = await service.delete_all_blocks(layout_id)
    return {"ok": True, "deleted": deleted}


@router.put("/{layout_id}/blocks", response_model=LayoutOut)
async def replace_layout_blocks(layout_id: str, data: BlocksReplace, db: AsyncSession = Depends(get_db)):
    """Replace all blocks of a layout with the given set (full state restore).

    Backs the editor's undo/redo: the client sends a state snapshot and the
    layout is atomically restored to it. Block ids from the payload are kept.
    """
    service = LayoutService(db)
    layout = await service.get_layout(layout_id)
    if not layout:
        raise HTTPException(status_code=404, detail="Layout not found")
    updated = await service.replace_blocks(layout_id, [b.model_dump() for b in data.blocks])
    return updated


@router.post("/{layout_id}/blocks/batch", response_model=BlocksBatchOut)
async def batch_blocks(layout_id: str, data: BlocksBatch, db: AsyncSession = Depends(get_db)):
    """Apply a batch of block operations in a single request.

    Backs the editor's multi-selection operations: group move, group
    property edit, group delete, group duplicate. One request instead of
    N, so the client records a single undo step.
    """
    service = LayoutService(db)
    # parent_id may be explicitly null (drag out of a container) — restore it
    # after exclude_none so the service can un-parent the block.
    updates = []
    for b in data.update:
        d = b.model_dump(exclude_none=True)
        if "parent_id" in b.model_fields_set:
            d["parent_id"] = b.parent_id
        updates.append(d)
    try:
        _, created, updated, deleted = await service.batch_blocks(
            layout_id,
            create=[b.model_dump() for b in data.create],
            update=updates,
            delete=data.delete,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    layout = await service.get_layout(layout_id)
    if not layout:
        raise HTTPException(status_code=404, detail="Layout not found")
    return BlocksBatchOut(created=created, updated=updated, deleted=deleted)


# ── Rendering ─────────────────────────────────────────────

@router.get("/{layout_id}/render", response_model=RenderOut)
async def render_layout(
    layout_id: str,
    char_width_px: float = Query(default=12.0, ge=1, le=50),
    char_height_px: float = Query(default=14.4, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Render layout to pseudo-graphic ASCII art.

    char_width_px / char_height_px — measured pixel dimensions of a single
    character.  JS measures the real .ascii-art character size and passes
    them back so overlays match exactly.
    """
    service = LayoutService(db)
    ascii_art = await service.render_layout(layout_id)
    if ascii_art is None:
        raise HTTPException(status_code=404, detail="Layout not found")

    # Generate HTML preview with block overlays and resize handles
    layout = await service.get_layout(layout_id)
    html = ""
    if layout:
        # Canvas = layout size expanded to fit blocks outside the bounds
        # (the ASCII grid is rendered the same way).
        canvas_w, canvas_h = service.canvas_size(layout)
        # Compute exact pixel dimensions so the art layer and overlays share
        # the same size.
        pre_width = canvas_w * char_width_px
        pre_height = round(canvas_h * char_height_px, 1)
        pad = 16.0
        # Padding lives on .render-wrapper; the art layer has no margin so
        # overlay coordinates (padding_offset + grid * char_size) align
        # exactly.  It is a <div>, not a <pre>: the HTML parser strips the
        # first newline right after a <pre> start tag, which would drop the
        # first row when the art starts with an empty row (topmost block
        # not at y=0) and shift the art up one row relative to the overlays.
        ascii_html = (
            f'<div class="ascii-art" style="font-family: monospace; font-size: 12px; '
            f'line-height: 1.2; display: block; white-space: pre; '
            f'width:{pre_width}px; height:{pre_height}px; '
            f'background: #1a1a2e; color: #e0e0e0;">'
            f"{ascii_art.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')}</div>"
        )
        blocks_data = _serialize_blocks_for_html(layout.blocks)
        block_previews_html = PseudoGraphicRenderer.render_html_preview(
            blocks_data,
            char_width_px=char_width_px,
            char_height_px=char_height_px,
            padding_offset=pad,
        )
        # Layout bounds overlay: a set width/height draws a visual line on
        # the editor canvas. It does not affect block placement or the
        # canvas size, and it is not part of the ASCII art.
        bounds_html = PseudoGraphicRenderer.render_bounds_html(
            layout.width,
            layout.height,
            char_width_px=char_width_px,
            char_height_px=char_height_px,
            padding_offset=pad,
        )
        html = (
            f'<div class="render-wrapper" '
            f'style="width:{pre_width}px; height:{pre_height}px;">'
            f"{ascii_html}"
            f"{bounds_html}"
            f"{block_previews_html}"
            f"</div>"
        )

    return RenderOut(ascii=ascii_art, html=html)


def _serialize_blocks_for_html(blocks: list) -> list[dict]:
    """Serialize ORM blocks to nested dicts for HTML preview generation.

    Children are nested recursively (arbitrary depth) so the Python HTML
    preview matches the JS renderer, which builds the full tree from the
    flat list. A block whose parent is missing from the set is a root.
    """
    by_id = {b.id: b for b in blocks}

    def to_dict(block) -> dict:
        return {
            "id": block.id,
            "x": block.x,
            "y": block.y,
            "width": block.width,
            "height": block.height,
            "block_type": block.block_type,
            "content": block.content,
            "border_style": block.border_style,
            "meta": block.meta or {},
            "order": block.order,
            "children": [to_dict(c) for c in blocks if c.parent_id == block.id],
        }

    return [to_dict(b) for b in blocks if not (b.parent_id and b.parent_id in by_id)]


@router.get("/{layout_id}/export", response_model=ExportOut)
async def export_layout(layout_id: str, db: AsyncSession = Depends(get_db)):
    """Export layout in multiple formats."""
    service = LayoutService(db)

    json_data = await service.export_json(layout_id)
    markdown = await service.export_markdown(layout_id)
    ascii_art = await service.render_layout(layout_id)

    return ExportOut(layout_json=json_data, markdown=markdown, ascii=ascii_art)


# ── ASCII import ──────────────────────────────────────────

class AsciiImport(BaseModel):
    ascii: str = Field(..., min_length=1)
    mode: str = Field(default="replace", pattern="^(replace|add)$")


@router.post("/{layout_id}/import-ascii", response_model=LayoutOut)
async def import_ascii(layout_id: str, data: AsciiImport, db: AsyncSession = Depends(get_db)):
    """Import blocks from pseudographic ASCII text into a layout.

    Parses the ASCII art back into blocks and inserts them.
    mode="replace" — replaces all existing blocks.
    mode="add"     — appends the parsed blocks alongside existing ones.
    """
    from boxframe.services.ascii_parser import parse_ascii

    service = LayoutService(db)
    layout = await service.get_layout(layout_id)
    if not layout:
        raise HTTPException(status_code=404, detail="Layout not found")

    _, _, blocks = parse_ascii(data.ascii)
    if not blocks:
        raise HTTPException(status_code=400, detail="No blocks detected in ASCII input")

    if data.mode == "replace":
        updated = await service.replace_blocks(layout_id, blocks)
    else:
        existing = [
            {
                "id": b.id, "block_type": b.block_type,
                "x": b.x, "y": b.y,
                "width": b.width, "height": b.height,
                "content": b.content, "border_style": b.border_style,
                "parent_id": b.parent_id, "meta": b.meta or {},
                "order": b.order,
            }
            for b in layout.blocks
        ]
        max_order = max((b.order for b in layout.blocks), default=-1)
        for b in blocks:
            b["order"] = b["order"] + max_order + 1
        all_blocks = existing + blocks
        updated = await service.replace_blocks(layout_id, all_blocks)

    if not updated:
        raise HTTPException(status_code=500, detail="Import failed")
    return updated
