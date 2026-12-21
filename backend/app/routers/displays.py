"""Obrazovky: přístup k živému obrazu vybraných kamer pro CARACAL a jiné přehrávače (mpv, VLC).

Obrazovka dostane vlastní token, ne uživatelský účet: vidí jen vybrané kamery, jen živě, a dá se kdykoli zrušit. Heslo
k NVR nikdy nedostane a na NVR ani nemusí po síti dosáhnout, video jde přes Elenvar (MPEG-TS přes HTTP).
Token se posílá jako Bearer, nebo jako heslo v Basic (uživatelské jméno je libovolné), což umí každý přehrávač.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import time
from collections import Counter
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import go2rtc, video
from ..audit import add_audit, client_ip
from ..db import SessionLocal, get_db, utcnow
from ..deps import AuthContext, require_admin
from ..hikvision import live_rtsp_path
from ..models import Camera, DisplayToken, Nvr
from ..ratelimit import display_ip_limiter
from ..security import hash_token, new_token
from ..version import VERSION
from ..views import camera_state
from .cameras import live_stream_name, snapshot_of

log = logging.getLogger("elenvar.display")
router = APIRouter(tags=["displays"])

TOKEN_PREFIX = "elv_"
MAX_STREAMS_PER_DISPLAY = 16
MAX_STREAMS = 64
TOKEN_CHECK_INTERVAL = 15.0
TOUCH_INTERVAL = 60.0
_streams: Counter[int] = Counter()


# --- správa (administrátor) ---------------------------------------------------

class DisplayIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    # None = všechny kamery, i ty, které přibudou
    camera_ids: list[int] | None = Field(default=None, max_length=1000)


class DisplayUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    camera_ids: list[int] | None = Field(default=None, max_length=1000)
    enabled: bool | None = None


def _view(d: DisplayToken) -> dict:
    return {
        "id": d.id,
        "name": d.name,
        "prefix": d.prefix,
        "camera_ids": d.camera_ids(),
        "enabled": d.enabled,
        "created_at": d.created_at,
        "last_used_at": d.last_used_at,
        "last_ip": d.last_ip,
        "streams": _streams[d.id],
    }


def _ids(ids: list[int] | None) -> str:
    return "" if ids is None else json.dumps(sorted(set(ids)))


async def _get(db: AsyncSession, display_id: int) -> DisplayToken:
    d = await db.get(DisplayToken, display_id)
    if d is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Obrazovka neexistuje.")
    return d


@router.get("/api/displays")
async def list_displays(_: AuthContext = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    return [_view(d) for d in (await db.scalars(select(DisplayToken).order_by(DisplayToken.name))).all()]


@router.post("/api/displays", status_code=201)
async def create_display(
    body: DisplayIn, request: Request, ctx: AuthContext = Depends(require_admin), db: AsyncSession = Depends(get_db)
):
    token = TOKEN_PREFIX + new_token()
    d = DisplayToken(name=body.name.strip(), token_hash=hash_token(token), prefix=token[:10], cameras_json=_ids(body.camera_ids))
    db.add(d)
    add_audit(db, request, "display_created", f"Přidána obrazovka {d.name}", user=ctx.user)
    await db.commit()
    # token se ukáže jen teď, v databázi je jen jeho otisk
    return {**_view(d), "token": token}


@router.patch("/api/displays/{display_id}")
async def update_display(
    display_id: int, body: DisplayUpdate, request: Request, ctx: AuthContext = Depends(require_admin), db: AsyncSession = Depends(get_db)
):
    d = await _get(db, display_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name"):
        d.name = changes["name"].strip()
    if "camera_ids" in changes:
        d.cameras_json = _ids(changes["camera_ids"])
    if changes.get("enabled") is not None:
        d.enabled = changes["enabled"]
    add_audit(db, request, "display_updated", f"Upravena obrazovka {d.name}", user=ctx.user)
    await db.commit()
    return _view(d)


@router.delete("/api/displays/{display_id}")
async def delete_display(display_id: int, request: Request, ctx: AuthContext = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    d = await _get(db, display_id)
    add_audit(db, request, "display_deleted", f"Smazána obrazovka {d.name}", user=ctx.user)
    await db.delete(d)
    await db.commit()
    return {"ok": True}


# --- rozhraní pro obrazovky ----------------------------------------------------

def _token_of(request: Request) -> str:
    kind, _, value = request.headers.get("authorization", "").partition(" ")
    value = value.strip()
    if kind.lower() == "bearer":
        return value
    if kind.lower() == "basic":
        try:
            return base64.b64decode(value, validate=True).decode().partition(":")[2]
        except (binascii.Error, UnicodeDecodeError):
            return ""
    return ""


async def display_auth(request: Request, db: AsyncSession = Depends(get_db)) -> DisplayToken:
    ip, token = client_ip(request), _token_of(request)
    if display_ip_limiter.blocked(ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Příliš mnoho pokusů, zkuste to za chvíli.")
    d = await db.scalar(select(DisplayToken).where(DisplayToken.token_hash == hash_token(token))) if token.startswith(TOKEN_PREFIX) and len(token) < 128 else None
    if d is None or not d.enabled:
        if token:   # první dotaz přehrávače bez přihlášení není pokus o uhodnutí
            display_ip_limiter.hit(ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Neplatný nebo zrušený přístup obrazovky.", headers={"WWW-Authenticate": 'Basic realm="Elenvar"'})
    now = utcnow()
    if d.last_used_at is None or (now - d.last_used_at).total_seconds() > TOUCH_INTERVAL or d.last_ip != ip:
        d.last_used_at, d.last_ip = now, ip
        await db.commit()
    return d


async def _camera(db: AsyncSession, d: DisplayToken, camera_id: int) -> tuple[Camera, Nvr]:
    cam = await db.get(Camera, camera_id) if d.allows(camera_id) else None
    nvr = await db.get(Nvr, cam.nvr_id) if cam else None
    if cam is None or nvr is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kamera neexistuje.")
    if not nvr.enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Zařízení je vypnuté.")
    return cam, nvr


@router.get("/api/display/v1/cameras")
async def display_cameras(d: DisplayToken = Depends(display_auth), db: AsyncSession = Depends(get_db)):
    nvrs = {n.id: n for n in (await db.scalars(select(Nvr).where(Nvr.enabled))).all()}
    cams = (await db.scalars(select(Camera).order_by(Camera.nvr_id, Camera.channel))).all()
    return {
        "version": VERSION,
        "display": d.name,
        "cameras": [
            {
                "id": c.id,
                "name": c.display_name,
                "recorder": nvrs[c.nvr_id].name,
                "state": camera_state(c, nvrs[c.nvr_id]),
                "stream": f"/api/display/v1/cameras/{c.id}/stream.ts",
                "snapshot": f"/api/display/v1/cameras/{c.id}/snapshot",
            }
            for c in cams
            if c.nvr_id in nvrs and d.allows(c.id)
        ],
    }


@router.get("/api/display/v1/cameras/{camera_id}/snapshot")
async def display_snapshot(camera_id: int, d: DisplayToken = Depends(display_auth), db: AsyncSession = Depends(get_db)) -> Response:
    cam, nvr = await _camera(db, d, camera_id)
    return await snapshot_of(cam, nvr)


async def _still_valid(display_id: int, camera_id: int) -> bool:
    async with SessionLocal() as db:
        d = await db.get(DisplayToken, display_id)
        return d is not None and d.enabled and d.allows(camera_id)


@router.get("/api/display/v1/cameras/{camera_id}/stream.ts")
async def display_stream(
    camera_id: int, quality: Literal["main", "sub"] = "sub", d: DisplayToken = Depends(display_auth), db: AsyncSession = Depends(get_db)
):
    cam, nvr = await _camera(db, d, camera_id)
    if _streams[d.id] >= MAX_STREAMS_PER_DISPLAY or _streams.total() >= MAX_STREAMS:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Obrazovka přehrává příliš mnoho kamer najednou.")
    display_id, name = d.id, live_stream_name(nvr.id, cam.channel, quality)
    try:
        source = await video.source_for(nvr, live_rtsp_path(cam.channel, quality))
        await go2rtc.ensure_stream(name, source)
    except (RuntimeError, go2rtc.Go2rtcError) as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    await db.close()   # spojení do databáze se po dobu videa nedrží

    _streams[display_id] += 1
    client = httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=5.0))

    async def finish() -> None:
        _streams[display_id] -= 1
        if _streams[display_id] <= 0:
            del _streams[display_id]
        await client.aclose()

    try:
        upstream = await client.send(client.build_request("GET", go2rtc.ts_url(name)), stream=True)
        if upstream.status_code != 200:
            await upstream.aclose()
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Kamera neposílá obraz.")
    except httpx.HTTPError as exc:
        await finish()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Kamera neposílá obraz.") from exc
    except HTTPException:
        await finish()
        raise

    async def body():
        checked = time.monotonic()
        try:
            async for chunk in upstream.aiter_raw():
                yield chunk
                if time.monotonic() - checked > TOKEN_CHECK_INTERVAL:   # zrušená obrazovka zhasne i uprostřed přenosu
                    checked = time.monotonic()
                    if not await _still_valid(display_id, camera_id):
                        return
        except httpx.HTTPError as exc:
            log.info("Stream %s ended: %s", name, exc)
        finally:
            await upstream.aclose()
            await finish()

    return StreamingResponse(body(), media_type="video/mp2t", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
