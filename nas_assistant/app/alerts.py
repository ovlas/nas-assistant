"""Alerts that reach people even with NAS Assistant closed: a disk that may be failing, a
backup that didn't work. Each one goes out once, when it starts (not at every check, not again
at every restart):

- a Home Assistant notification (the bell), gone by itself when the problem is over;
- a push on the phones with the Home Assistant app (their notify.mobile_app_* services): every
  phone, unless the Disks page says which ones; tapping it opens NAS Assistant;
- a banner in NAS Assistant for administrators, until they tap "Got it".
"""

import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Dict, List, Optional

import aiohttp

log = logging.getLogger("uvicorn.error")

FILE = Path(os.environ.get("NAS_ALERTS_FILE", "/data/alerts.json"))
LEVELS = {"disk_failing": "danger", "disk_warning": "warning", "backup_failed": "danger",
          "backup_late": "warning", "backup_missing": "warning", "backup_broken": "danger", "test": "info"}

TEXTS = {
    "disk_failing": {
        "en": "The disk {name} may break soon ({why}). Copy what matters elsewhere and replace it: NAS Assistant → Disks.",
        "it": "Il disco {name} potrebbe rompersi presto ({why}). Copia altrove quello che conta e sostituiscilo: NAS Assistant → Dischi.",
        "es": "El disco {name} podría romperse pronto ({why}). Copia en otro sitio lo importante y cámbialo: NAS Assistant → Discos.",
        "fr": "Le disque {name} pourrait lâcher bientôt ({why}). Copiez ailleurs ce qui compte et remplacez-le : NAS Assistant → Disques.",
        "de": "Die Festplatte {name} könnte bald ausfallen ({why}). Kopiere Wichtiges woanders hin und ersetze sie: NAS Assistant → Festplatten."},
    "disk_warning": {
        "en": "The disk {name} needs attention ({why}). See NAS Assistant → Disks.",
        "it": "Il disco {name} ha bisogno di attenzione ({why}). Guarda NAS Assistant → Dischi.",
        "es": "El disco {name} necesita atención ({why}). Mira NAS Assistant → Discos.",
        "fr": "Le disque {name} demande de l'attention ({why}). Voir NAS Assistant → Disques.",
        "de": "Die Festplatte {name} braucht Aufmerksamkeit ({why}). Siehe NAS Assistant → Festplatten."},
    "backup_failed": {
        "en": "Last night's backup didn't work ({why}). See NAS Assistant → Backup.",
        "it": "Il backup di stanotte non è riuscito ({why}). Guarda NAS Assistant → Backup.",
        "es": "La copia de esta noche no ha funcionado ({why}). Mira NAS Assistant → Copia.",
        "fr": "La sauvegarde de cette nuit n'a pas marché ({why}). Voir NAS Assistant → Sauvegarde.",
        "de": "Das Backup heute Nacht hat nicht geklappt ({why}). Siehe NAS Assistant → Backup."},
    "backup_late": {
        "en": "No backup has worked for {days} days. See NAS Assistant → Backup.",
        "it": "Nessun backup riuscito da {days} giorni. Guarda NAS Assistant → Backup.",
        "es": "Ninguna copia ha funcionado desde hace {days} días. Mira NAS Assistant → Copia.",
        "fr": "Aucune sauvegarde n'a marché depuis {days} jours. Voir NAS Assistant → Sauvegarde.",
        "de": "Seit {days} Tagen hat kein Backup geklappt. Siehe NAS Assistant → Backup."},
    "backup_missing": {
        "en": "The backup disk is not connected: tonight's backup couldn't run. Plug it in again.",
        "it": "Il disco di backup non è collegato: il backup di stanotte non è partito. Ricollegalo.",
        "es": "El disco de copia no está conectado: la copia de esta noche no se ha hecho. Vuelve a conectarlo.",
        "fr": "Le disque de sauvegarde n'est pas branché : la sauvegarde de cette nuit n'a pas pu se faire. Rebranchez-le.",
        "de": "Die Backup-Festplatte ist nicht angeschlossen: das Backup heute Nacht lief nicht. Schließe sie wieder an."},
    "backup_broken": {
        "en": "The backup check found {n} of {total} files different from the originals: they were copied again, but the backup disk may be failing. See NAS Assistant → Disks.",
        "it": "Il controllo del backup ha trovato {n} file su {total} diversi dagli originali: sono stati ricopiati, ma il disco di backup potrebbe avere problemi. Guarda NAS Assistant → Dischi.",
        "es": "La comprobación de la copia encontró {n} de {total} archivos distintos de los originales: se han copiado otra vez, pero el disco de copia podría fallar. Mira NAS Assistant → Discos.",
        "fr": "La vérification de la sauvegarde a trouvé {n} fichiers sur {total} différents des originaux : ils ont été recopiés, mais le disque de sauvegarde pourrait avoir un problème. Voir NAS Assistant → Disques.",
        "de": "Die Backup-Prüfung fand {n} von {total} Dateien, die vom Original abweichen: sie wurden neu kopiert, aber die Backup-Festplatte könnte Probleme haben. Siehe NAS Assistant → Festplatten."},
    "test": {
        "en": "Test: alerts from NAS Assistant arrive on this phone.",
        "it": "Prova: gli avvisi di NAS Assistant arrivano su questo telefono.",
        "es": "Prueba: los avisos de NAS Assistant llegan a este teléfono.",
        "fr": "Test : les alertes de NAS Assistant arrivent sur ce téléphone.",
        "de": "Test: Hinweise von NAS Assistant kommen auf diesem Telefon an."},
}
# Why a disk worries, in words (health.assess reasons).
REASONS = {
    "smart_failed": {"en": "its own check says it is failing", "it": "il suo controllo interno dice che sta cedendo",
                     "es": "su propia comprobación dice que falla", "fr": "son propre test dit qu'il lâche",
                     "de": "ihr eigener Test meldet einen Fehler"},
    "reallocated": {"en": "damaged sectors replaced", "it": "settori danneggiati sostituiti", "es": "sectores dañados reemplazados",
                    "fr": "secteurs abîmés remplacés", "de": "beschädigte Sektoren ersetzt"},
    "pending": {"en": "sectors it can't read", "it": "settori che non riesce a leggere", "es": "sectores que no puede leer",
                "fr": "secteurs illisibles", "de": "Sektoren, die sie nicht lesen kann"},
    "uncorrectable": {"en": "read errors it can't fix", "it": "errori di lettura che non riesce a correggere",
                      "es": "errores de lectura que no puede corregir", "fr": "erreurs de lecture non corrigibles",
                      "de": "Lesefehler, die sie nicht beheben kann"},
    "media_errors": {"en": "errors in its memory", "it": "errori nella sua memoria", "es": "errores en su memoria",
                     "fr": "erreurs dans sa mémoire", "de": "Fehler im Speicher"},
    "worn": {"en": "almost worn out", "it": "quasi consumato", "es": "casi gastado", "fr": "presque usé", "de": "fast verschlissen"},
    "hot": {"en": "too hot", "it": "troppo caldo", "es": "demasiado caliente", "fr": "trop chaud", "de": "zu heiß"},
}

_lang = "en"


def _load() -> dict:
    try:
        data = json.loads(FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    try:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data))
        os.replace(tmp, FILE)
    except OSError as err:
        log.warning("Can't keep the alerts: %s", err)


def text(kind: str, **values) -> str:
    table = TEXTS[kind]
    return table.get(_lang, table["en"]).format(**values)


def reasons(codes: List[str]) -> str:
    return ", ".join(REASONS[c].get(_lang, REASONS[c]["en"]) for c in codes if c in REASONS)


def active() -> List[dict]:
    """The alerts still going on, newest first, for the administrators' banner."""
    items = [{"key": k, **v} for k, v in (_load().get("active") or {}).items()]
    return sorted(items, key=lambda a: -a.get("at", 0))


def seen(key: str) -> None:
    """"Got it" on the banner: it leaves the page (the problem itself may go on)."""
    data = _load()
    if key in (data.get("active") or {}):
        data["active"][key]["seen"] = True
        _save(data)


# --- Home Assistant ----------------------------------------------------------------------------

async def _core(method: str, path: str, body: Optional[dict] = None):
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        return None
    async with aiohttp.ClientSession(headers={"Authorization": f"Bearer {token}"},
                                     timeout=aiohttp.ClientTimeout(total=15)) as session:
        async with session.request(method, f"http://supervisor/core/api{path}", json=body) as resp:
            resp.raise_for_status()
            return await resp.json(content_type=None)


async def language() -> str:
    global _lang
    try:
        _lang = ((await _core("GET", "/config") or {}).get("language") or "en")[:2]
    except (aiohttp.ClientError, TimeoutError, ValueError):
        pass
    return _lang


SMALL_WORDS = {"di", "de", "da", "del", "della", "of", "von", "du", "la", "le", "el"}
SPELLED = {"iphone": "iPhone", "ipad": "iPad", "imac": "iMac", "macbook": "MacBook", "tv": "TV", "mac": "Mac"}
# Not a phone: the Home Assistant app also runs on tablets, computers, TVs and watches.
NOT_PHONES = {"tv", "appletv", "mac", "macbook", "imac", "ipad", "tablet", "tab", "watch", "vision", "pc", "desktop", "laptop"}


def _phone_name(service: str) -> str:
    """mobile_app_iphone_di_salvatore -> iPhone di Salvatore."""
    words = re.sub(r"^mobile_app_", "", service).split("_")
    return " ".join(SPELLED.get(w, w if w in SMALL_WORDS else w[:1].upper() + w[1:]) for w in words if w).strip()


def _is_phone(service: str) -> bool:
    words = re.sub(r"^mobile_app_", "", service).split("_")
    return not any(w in NOT_PHONES or w.startswith(("macbook", "ipad", "imac")) for w in words)


async def phones() -> List[dict]:
    """The phones with the Home Assistant app, and whether they get the alerts."""
    try:
        domains = await _core("GET", "/services") or []
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        log.info("Can't list the phones: %s", err)
        return []
    services = sorted(s for d in domains if d.get("domain") == "notify"
                      for s in (d.get("services") or {}) if s.startswith("mobile_app_"))
    chosen = _load().get("phones")
    # Until someone chooses: every phone, not the tablets, computers and TVs.
    return [{"id": s, "name": _phone_name(s), "on": s in chosen if chosen is not None else _is_phone(s)}
            for s in services]


async def set_phone(service: str, on: bool) -> List[dict]:
    listed = await phones()
    if service not in {p["id"] for p in listed}:
        from fastapi import HTTPException
        raise HTTPException(404, "Phone not found")
    current = {p["id"] for p in listed if p["on"]}
    current = current | {service} if on else current - {service}
    data = _load()
    data["phones"] = sorted(current)
    _save(data)
    return await phones()


def _open_url() -> str:
    """Where a tap on the push goes: NAS Assistant in the Home Assistant app."""
    slug = os.environ.get("HOSTNAME", "").replace("-", "_")
    return f"/hassio/ingress/{slug}" if slug else "/"


async def _push(key: str, message: str, level: str, only: Optional[List[str]] = None) -> int:
    sent = 0
    for phone in await phones():
        if not phone["on"] or (only is not None and phone["id"] not in only):
            continue
        data = {"tag": f"nas_assistant_{key}", "group": "nas_assistant", "url": _open_url(), "clickAction": _open_url()}
        if level == "danger":
            data.update({"push": {"interruption-level": "time-sensitive"}, "priority": "high", "ttl": 0})
        try:
            await _core("POST", f"/services/notify/{phone['id']}",
                        {"title": "NAS Assistant", "message": message, "data": data})
            sent += 1
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            log.info("Push to %s didn't go: %s", phone["id"], err)
    return sent


async def _bell(key: str, message: str) -> None:
    try:
        await _core("POST", "/services/persistent_notification/create",
                    {"title": "NAS Assistant", "message": message, "notification_id": f"nas_assistant_{key}"})
    except (aiohttp.ClientError, TimeoutError, ValueError):
        pass


# --- Raising and clearing ----------------------------------------------------------------------

async def raise_alert(key: str, kind: str, why_codes: Optional[List[str]] = None, **values) -> bool:
    """Start an alert (once: the same alert still going on is not sent again). True if sent.
    why_codes: a disk's health reasons, put in words in Home Assistant's language."""
    data = _load()
    current = (data.get("active") or {}).get(key)
    if current and current.get("kind") == kind:
        return False
    await language()
    if why_codes is not None:
        values["why"] = reasons(why_codes) or kind
    message = text(kind, **values)
    data.setdefault("active", {})[key] = {"kind": kind, "level": LEVELS[kind], "message": message,
                                          "at": int(time.time()), "seen": False}
    _save(data)
    log.warning("Alert: %s", message)
    await _bell(key, message)
    await _push(key, message, LEVELS[kind])
    return True


async def clear(key: str) -> None:
    """The problem is over: the alert leaves the banner and Home Assistant's notifications."""
    data = _load()
    if key not in (data.get("active") or {}):
        return
    data["active"].pop(key)
    _save(data)
    try:
        await _core("POST", "/services/persistent_notification/dismiss", {"notification_id": f"nas_assistant_{key}"})
    except (aiohttp.ClientError, TimeoutError, ValueError):
        pass


async def test(service: str) -> bool:
    await language()
    return await _push("test", text("test"), "info", only=[service]) > 0


_loop: Optional[asyncio.AbstractEventLoop] = None


def bind_loop() -> None:
    global _loop
    _loop = asyncio.get_running_loop()


def run_soon(coro) -> None:
    """From a worker thread (the backup runs in one): hand the alert to the event loop."""
    if _loop and _loop.is_running():
        asyncio.run_coroutine_threadsafe(coro, _loop)
    else:
        coro.close()
