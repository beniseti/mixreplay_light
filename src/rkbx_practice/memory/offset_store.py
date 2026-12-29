"""De dónde salen los offsets de la versión de Rekordbox que está abierta (decisión del usuario:
firmas + comprobaciones + descarga + calibración en la app).

Orden al conectar:

1. **Archivo propio** `<versión>.json` (calibrado en la app o a mano) en la carpeta de offsets del
   usuario (`paths.user_offsets_dir()`) o en la del programa (`rekordbox.offsets_dir`).
2. **Descargado** del servidor (`rekordbox.offsets_url`; si no hay, `<cloud.url>/api/v1/offsets`):
   `<versión>.json`. Se guarda en la carpeta del usuario (`"_source": "download"`) y en cada conexión
   se vuelve a pedir, por si cambió en el servidor (que los baja de GitHub); sin red se usa la copia.
3. **Firmas** (`signatures.json`, local o descargado): se buscan en el código de `rekordbox.exe` las
   instrucciones que usan cada dato y de ahí sale su dirección en esta versión. El resultado se
   guarda como `<versión>.json` con `"_source": "signatures"`; un archivo así nunca tapa a uno
   descargado (se vuelve a intentar la descarga antes de usarlo).
4. **Versión cercana, de prueba** (decisión del usuario, diciembre 2026: «entre versiones minor que
   se pueda compartir un offset… por si algo funciona»): si no hay nada para la versión exacta, los
   offsets de la versión más cercana de la MISMA serie (7.3.12 → 7.3.2: mismos dos primeros
   números), del disco o del servidor (`GET <offsets_url>` lista las versiones). Se usan tal cual,
   sin guardarlos como de esta versión; la ventana lo dice («offsets de 7.3.2, de prueba») y lo que
   lea valores imposibles se desactiva. `rekordbox.use_nearby_versions: false` lo apaga.
5. **Por nombre** (decisión del usuario, 28 diciembre 2026): lo que se busca por el nombre de su clase
   (`FieldSpec.named`) y la lista de controles valen de cualquier serie (comprobado: lo de la 7.3.0, en la
   7.2.0). Va antes que las direcciones de una versión cercana. Las direcciones nunca salen de su serie.
6. Nada: modo limitado.

Antes la regla era no usar nunca los offsets de otra versión (CLAUDE.md §3); el usuario la cambió
para la misma serie. Todo lo que sale de 2, 3 y 4 pasa además por las comprobaciones de
`validation.py` al conectar. Los fallos de red o de firmas se recuerdan 10 minutos para no
repetirlos en cada reintento de conexión (cada 3 s en modo limitado).
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path

from .offsets import OffsetsError, OffsetTable, normalize_version
from .rtti import class_of, find_class_vtable
from ..ui.i18n import tr

log = logging.getLogger(__name__)

RETRY_AFTER_S = 600.0
_failed: dict[tuple[str, str], float] = {}


@dataclass
class FoundTable:
    table: OffsetTable
    source: str            # "local", "download", "signatures" o "nearby" (otra versión, de prueba)
    path: Path | None
    notes: list[str]
    from_version: str | None = None      # con "nearby": la versión de la que son los offsets

    @property
    def label(self) -> str:
        if self.source == "nearby":
            return tr("offsets de Rekordbox {from_version}, de prueba", from_version=self.from_version)
        return {"local": tr("offsets propios"), "download": tr("offsets descargados"),
                "signatures": tr("offsets hallados con firmas")}.get(self.source, self.source)


def _bundled(path: Path) -> bool:
    """Tabla que viene dentro del programa instalado: se pide antes la del servidor (puede ser más
    nueva) y esta queda para cuando no hay red."""
    from ..paths import installed_mode, user_offsets_dir
    return installed_mode() and Path(path).parent.resolve() != Path(user_offsets_dir()).resolve()


def search_dirs(cfg) -> list[Path]:
    from ..paths import user_offsets_dir
    out: list[Path] = []
    for d in (user_offsets_dir(), cfg.resolve_path(cfg.rekordbox.offsets_dir)):
        d = Path(d)
        if d not in out:
            out.append(d)
    return out


def offsets_url(cfg) -> str | None:
    url = getattr(cfg.rekordbox, "offsets_url", None)
    if url:
        return url.rstrip("/")
    cloud = getattr(getattr(cfg, "cloud", None), "url", None)
    return f"{cloud.rstrip('/')}/api/v1/offsets" if cloud else None


def _recently_failed(kind: str, version: str) -> bool:
    t = _failed.get((kind, version))
    return t is not None and time.monotonic() - t < RETRY_AFTER_S


def _mark_failed(kind: str, version: str) -> None:
    _failed[(kind, version)] = time.monotonic()


def reset_failures() -> None:
    _failed.clear()


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.error("Archivo de offsets inválido %s: %s", path, exc)
        return None


def _local(cfg, version: str, want_source: str) -> tuple[OffsetTable, Path] | None:
    """`<versión>.json` local; `want_source` = "own" (no hechos con firmas) o "signatures"."""
    for d in search_dirs(cfg):
        path = d / f"{version}.json"
        if not path.is_file():
            continue
        data = _read_json(path)
        if data is None:
            continue
        is_sig = data.get("_source") == "signatures"
        if is_sig != (want_source == "signatures"):
            continue
        try:
            table = OffsetTable.from_dict(data, source=path)
        except (OffsetsError, ValueError) as exc:
            log.error("Archivo de offsets inválido %s: %s", path, exc)
            continue
        if table.version == version:
            return table, path
    return None


def _download(url: str, timeout: float = 5.0) -> dict | None:
    req = urllib.request.Request(url, headers={"User-Agent": "MixReplay", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:      # noqa: S310 (URL de config)
            return json.loads(resp.read(2_000_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            log.warning("Descarga de offsets %s: HTTP %s", url, exc.code)
    except (OSError, ValueError) as exc:
        log.warning("Descarga de offsets %s: %s", url, exc)
    return None


def _save(directory: Path, name: str, data: dict) -> Path | None:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / name
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
        return path
    except OSError as exc:
        log.warning("No se pudieron guardar los offsets en %s: %s", directory, exc)
        return None


def download_table(cfg, version: str, fetch=None) -> tuple[OffsetTable, Path | None] | None:
    fetch = fetch or _download
    base = offsets_url(cfg)
    if not base or not getattr(cfg.rekordbox, "download_offsets", True) or _recently_failed("download", version):
        return None
    data = fetch(f"{base}/{version}.json")
    if not data:
        _mark_failed("download", version)
        return None
    try:
        table = OffsetTable.from_dict(data)
    except (OffsetsError, ValueError) as exc:
        log.warning("Offsets descargados no válidos: %s", exc)
        _mark_failed("download", version)
        return None
    if table.version != version:
        _mark_failed("download", version)
        return None
    data = dict(data, _source="download")
    path = _save(search_dirs(cfg)[0], f"{version}.json", data)
    return OffsetTable.from_dict(data, source=path), path


def _signature_set(cfg, version: str, fetch):
    from .signatures import load_signatures
    for d in search_dirs(cfg):
        sigs = load_signatures(d)
        if sigs is not None and sigs.applies_to(version):
            return sigs
    base = offsets_url(cfg)
    if not base or not getattr(cfg.rekordbox, "download_offsets", True) or _recently_failed("sigdl", version):
        return None
    data = fetch(f"{base}/signatures.json")
    if not data:
        _mark_failed("sigdl", version)
        return None
    user_dir = search_dirs(cfg)[0]
    if _save(user_dir, "signatures.json", data) is None:
        return None
    sigs = load_signatures(user_dir)
    return sigs if sigs is not None and sigs.applies_to(version) else None


def resolve_with_signatures(cfg, version: str, mem, fetch=None) -> tuple[OffsetTable, Path | None, list[str]] | None:
    fetch = fetch or _download
    if not getattr(cfg.rekordbox, "use_signatures", True) or mem is None or _recently_failed("sig", version):
        return None
    try:
        sigs = _signature_set(cfg, version, fetch)
    except Exception:  # noqa: BLE001  (un archivo de firmas roto no puede tirar la conexión)
        log.exception("Firmas")
        sigs = None
    if sigs is None:
        _mark_failed("sig", version)
        return None
    t0 = time.monotonic()
    try:
        data, problems = sigs.resolve(mem, version)
    except Exception:  # noqa: BLE001
        log.exception("No se pudieron aplicar las firmas")
        _mark_failed("sig", version)
        return None
    log.info("Firmas resueltas en %.1f s (%d problemas)", time.monotonic() - t0, len(problems))
    try:
        table = OffsetTable.from_dict(data)
    except (OffsetsError, ValueError) as exc:
        log.warning("Las firmas no dieron una tabla válida: %s", exc)
        _mark_failed("sig", version)
        return None
    if not table.decks and not table.globals:
        _mark_failed("sig", version)
        return None
    data = dict(data, version=version, _source="signatures")
    path = _save(search_dirs(cfg)[0], f"{version}.json", data)
    return table, path, problems


_VERSION_NAME = re.compile(r"\d+(?:\.\d+)+")


def _parts(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.split("."))


def same_series(a: str, b: str) -> bool:
    """7.3.2 y 7.3.12 son de la misma serie (mismos dos primeros números); 7.2.3 y 7.3.0, no."""
    pa, pb = _parts(a), _parts(b)
    return len(pa) >= 2 and len(pb) >= 2 and pa[:2] == pb[:2] and pa != pb


def _distance(a: str, b: str) -> tuple[int, ...]:
    """Lo lejos que están dos versiones de la misma serie (para elegir la más cercana)."""
    pa, pb = _parts(a), _parts(b)
    n = max(len(pa), len(pb))
    pa, pb = pa + (0,) * (n - len(pa)), pb + (0,) * (n - len(pb))
    return tuple(abs(x - y) for x, y in zip(pa[2:], pb[2:]))


def nearby_local(dirs: list[Path], version: str) -> dict[str, tuple[Path, dict]]:
    """`<otra versión>.json` de la misma serie en las carpetas (si está en varias, manda la primera)."""
    out: dict[str, tuple[Path, dict]] = {}
    for d in dirs:
        if not Path(d).is_dir():
            continue
        for path in sorted(Path(d).glob("*.json")):
            name = path.name[:-5]
            if not _VERSION_NAME.fullmatch(name):
                continue                  # .candidates.json, signatures.json, _example.json…
            v = normalize_version(name)
            if not v or v in out or not same_series(v, version):
                continue
            data = _read_json(path)
            if data and (data.get("decks") or data.get("global")):
                out[v] = (path, data)
    return out


def nearby_choices(local: dict, remote: list[str], version: str) -> list[str]:
    """Versiones de la misma serie, de la más cercana a la más lejana (empate: la anterior)."""
    return sorted(set(local) | set(remote), key=lambda v: (_distance(v, version), _parts(v)))


def find_nearby(cfg, version: str, fetch=None) -> tuple[OffsetTable, Path | None, str] | None:
    """Offsets de la versión más cercana de la misma serie (paso 4 del docstring del módulo)."""
    hit = nearby_offsets(cfg, version, fetch)
    return (hit[2], hit[3], hit[0]) if hit else None


def nearby_offsets(cfg, version: str, fetch=None) -> tuple[str, dict, OffsetTable, Path | None] | None:
    """(versión, datos del archivo, tabla, ruta) de la versión más cercana de la misma serie.

    También lo usa la calibración: cada dato prueba primero la dirección de esa versión."""
    if not getattr(cfg.rekordbox, "use_nearby_versions", True):
        return None
    fetch = fetch or _download
    local = nearby_local(search_dirs(cfg), version)
    remote: list[str] = []
    base = offsets_url(cfg)
    online = bool(base) and getattr(cfg.rekordbox, "download_offsets", True) \
        and not _recently_failed("nearby", version)
    if online:
        index = fetch(base)
        names = index.get("versions") if isinstance(index, dict) else None
        if isinstance(names, list):
            remote = [v for v in (normalize_version(str(x)) for x in names)
                      if v and v not in local and same_series(v, version)]
    for v in nearby_choices(local, remote, version):
        if v in local:
            path, data = local[v]
        else:
            data = fetch(f"{base}/{v}.json")
            if not isinstance(data, dict) or normalize_version(data.get("version")) != v:
                continue
            data = dict(data, _source="download")
            path = _save(search_dirs(cfg)[0], f"{v}.json", data)   # es un archivo bueno de esa versión
        try:
            table = OffsetTable.from_dict(data, source=path)
        except (OffsetsError, ValueError) as exc:
            log.warning("Offsets de %s no válidos: %s", v, exc)
            continue
        if table.version == v and (table.decks or table.globals):
            log.info("Sin offsets para %s: se prueban los de %s", version, v)
            return v, data, table, path
    if online:
        _mark_failed("nearby", version)        # no preguntar al servidor en cada reintento
    return None


def _other_files(cfg, version: str) -> list[tuple[str, dict]]:
    """Tablas de las demás versiones: primero las de la misma serie y, en cada grupo, la más cercana. De otra
    serie solo se puede usar lo que va por nombre."""
    out: list[tuple[tuple, str, dict]] = []
    for d in search_dirs(cfg):
        for path in sorted(d.glob("*.json")) if d.is_dir() else ():
            other = path.name[:-5]
            if _VERSION_NAME.fullmatch(other) and normalize_version(other) != version:
                pa, pb = _parts(other), _parts(version)
                n = max(len(pa), len(pb))
                pa, pb = pa + (0,) * (n - len(pa)), pb + (0,) * (n - len(pb))
                out.append(((not same_series(other, version), tuple(abs(x - y) for x, y in zip(pa, pb))),
                            other, _read_json(path) or {}))
    return [(other, data) for _order, other, data in sorted(out, key=lambda x: x[0])]


def named_table(cfg, version: str, mem) -> tuple[OffsetTable, str] | None:
    """Tabla hecha solo con lo que se busca por el nombre de su clase, venga de la versión que venga, y la
    versión de la que sale el tema. None si en este ejecutable no están las clases del tema y del fader."""
    if mem is None or not getattr(cfg.rekordbox, "use_nearby_versions", True):
        return None
    where: dict[tuple[str, int], int | None] = {}

    def here(spec):
        key = (spec.class_name, spec.class_base)
        if key not in where:
            where[key] = spec.vtable if class_of(mem, spec.vtable) == key else find_class_vtable(mem, *key)
        return None if where[key] is None else replace(spec, vtable=where[key])

    decks: dict[int, dict] = {}
    globals_: dict = {}
    origin = None
    for other, data in _other_files(cfg, version):
        try:
            table = OffsetTable.from_dict(data)
        except (OffsetsError, ValueError):
            continue
        for fields, into in [*((f, decks.setdefault(n, {})) for n, f in table.decks.items()),
                             (table.globals, globals_)]:
            for name, spec in fields.items():
                if spec.named and name not in into and (found := here(spec.named)):
                    into[name] = found
                    if name == "track_path":
                        origin = origin or other
    if not all({"track_path", "fader"} <= decks.get(n, {}).keys() for n in (1, 2)):
        return None
    log.info("Sin offsets para %s: se lee por nombre, como en %s", version, origin)
    return OffsetTable(version=version, decks=decks, globals=globals_), origin


def add_named_fields(cfg, table: OffsetTable, version: str | None) -> OffsetTable:
    """Completa la tabla con los datos que se buscan por el nombre de su clase (`FieldSpec.named`) y que no lleva:
    calibrar en una versión nueva solo lo que falta no debe quitar lo que ya se leía por nombre."""
    v = normalize_version(version)
    if v is None:
        return table
    decks = {n: dict(fields) for n, fields in table.decks.items()}
    globals_ = dict(table.globals)
    for _other, data in _other_files(cfg, v):
        try:
            other = OffsetTable.from_dict(data)
        except (OffsetsError, ValueError):
            continue
        for n, more in other.decks.items():
            for name, spec in more.items():
                if spec.named:
                    decks.setdefault(n, {}).setdefault(name, spec.named)
        for name, spec in other.globals.items():
            if spec.named:
                globals_.setdefault(name, spec.named)
    return replace(table, decks=decks, globals=globals_)


def find_controls(cfg, table: OffsetTable, version: str | None) -> dict | None:
    """Bloque ``controls`` de la tabla o, si no lo lleva (calibrada en este PC, otra versión), el de la
    versión más cercana: su vtable se vuelve a buscar por el nombre de la clase."""
    v = normalize_version(version)
    if table.controls or v is None:
        return table.controls
    return next((d["controls"] for _other, d in _other_files(cfg, v) if isinstance(d.get("controls"), dict)), None)


def find_table(cfg, version: str | None, mem=None, fetch=None) -> FoundTable | None:
    """Tabla para la versión abierta, en el orden del docstring del módulo: la exacta si la hay;
    si no, por nombre o con la de una versión cercana de la misma serie, de prueba."""
    v = normalize_version(version)
    if v is None:
        return None
    hit = _local(cfg, v, "own")
    if hit:
        data = _read_json(hit[1]) or {}
        if data.get("_source") == "download" or _bundled(hit[1]):
            # Copia descargada antes: se vuelve a pedir por si el servidor tiene una más nueva
            # (los offsets de GitHub sustituyen enteros a los anteriores); sin red, la de siempre.
            dl = download_table(cfg, v, fetch)
            if dl:
                return FoundTable(dl[0], "download", dl[1], [])
            return FoundTable(hit[0], "download", hit[1], [])
        return FoundTable(hit[0], "local", hit[1], [])
    dl = download_table(cfg, v, fetch)
    if dl:
        return FoundTable(dl[0], "download", dl[1], [])
    hit = _local(cfg, v, "signatures")
    if hit:
        return FoundTable(hit[0], "signatures", hit[1], [])
    res = resolve_with_signatures(cfg, v, mem, fetch)
    if res:
        return FoundTable(res[0], "signatures", res[1], res[2])
    near = find_nearby(cfg, v, fetch)
    if not near or not any("track_path" in f and f["track_path"].named for f in near[0].decks.values()):
        named = named_table(cfg, v, mem)
        if named:
            return FoundTable(named[0], "nearby", None, [], from_version=named[1])
    if near:
        return FoundTable(near[0], "nearby", near[1], [], from_version=near[2])
    return None
