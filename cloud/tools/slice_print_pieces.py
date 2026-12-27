"""Tiempo y filamento de cada pieza impresa, laminándolas con Bambu Studio → ``rkbx_cloud/print_pieces.json``.

Lo usa el panel de costes para decir qué hay que imprimir en cada presupuesto (``rkbx_cloud/print_plan.py``).
Hace falta el Bambu Studio instalado (Windows) y los STL, que no están en el repositorio:

    python cloud/tools/slice_print_pieces.py stl_luces/juego_actual_15cm stl_luces/letras_led_v7/cuerpos_negros \
        stl_luces/letras_led_v7/difusores_04_mas_luz stl_luces/letras_led_v7/union

Repetirlo si cambian las piezas; con ``--only
gancho_cable,A_cuerpo`` se rehacen solo esas y con ``--only todas``, las de esas carpetas; las demás se quedan como
estaban. Los difusores B se laminan como pide el ``LEEME.txt`` del juego: capa de 0,16 y relleno al 100 %. No abre ventanas ni toca los perfiles del usuario: usa una carpeta
temporal. El tiempo de las piezas pequeñas sale de una placa con dos copias: una sola tarda más, porque la
impresora frena para que se enfríe cada capa, y en un pedido casi nunca va sola.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

APP = Path(r"C:\Program Files\Bambu Studio")
PRINTER, PRESET, FILAMENT = "Bambu Lab A1 mini 0.4 nozzle", "0.20mm Standard @BBL A1M", "Bambu PLA Basic @BBL A1M"
DIFFUSER_PRESET, DIFFUSER_INFILL = "0.16mm Optimal @BBL A1M", "100%"        # los «difusor_B_…»
SMALL_S = 20 * 60           # por encima, una pieza ya no frena para enfriarse y basta con laminarla una vez
OUT = Path(__file__).resolve().parents[1] / "rkbx_cloud" / "print_pieces.json"


def flat(kind: str, name: str) -> dict:
    """Un perfil de Bambu Studio con todo lo que hereda."""
    data = json.loads((APP / "resources/profiles/BBL" / kind / f"{name}.json").read_text(encoding="utf-8"))
    base = flat(kind, data.pop("inherits")) if data.get("inherits") else {}
    return {**base, **data, "name": name, "from": "system"}


def slice_plate(stl: Path, copies: int, profiles: Path) -> list[dict]:
    """Placas de ``copies`` copias de una pieza, tal como las calcula Bambu Studio."""
    process = "diffuser" if stl.stem.startswith("difusor_B_") else "process"
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([str(APP / "bambu-studio.exe"), "--datadir", f"{tmp}/data",
                        "--load-settings", f"{profiles}/machine.json;{profiles}/{process}.json",
                        "--load-filaments", f"{profiles}/filament.json", "--slice", "0", "--arrange", "1",
                        "--outputdir", tmp, *[str(stl)] * copies], capture_output=True, timeout=600)
        result = json.loads((Path(tmp) / "result.json").read_text(encoding="utf-8"))
    if result["return_code"] != 0:
        raise RuntimeError(f"{stl.name}: {result['error_string']}")
    return result["sliced_plates"]


def measure(stl: Path, profiles: Path) -> dict:
    one = slice_plate(stl, 1, profiles)[0]
    out = {"one": one["total_predication"], "grams": round(one["filaments"][0]["total_used_g"], 1)}
    if out["one"] < SMALL_S:
        two = slice_plate(stl, 2, profiles)
        if len(two) == 1:
            out["two"] = two[0]["total_predication"]
    print(f"{stl.stem:40} {out['one'] / 60:6.1f} min  {out['grams']:6.1f} g", flush=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+", type=Path)
    ap.add_argument("--only", help="nombres separados por comas; las demás se quedan como estaban")
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    files = {f.stem: f for folder in a.folders for f in sorted(folder.rglob("*.stl"))}
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() and a.only else None
    if a.only and a.only != "todas":
        files = {k: files[k] for k in a.only.split(",")}
    with tempfile.TemporaryDirectory() as tmp:
        for kind, name in (("machine", PRINTER), ("process", PRESET), ("filament", FILAMENT)):
            (Path(tmp) / f"{kind}.json").write_text(json.dumps(flat(kind, name)), encoding="utf-8")
        (Path(tmp) / "diffuser.json").write_text(json.dumps({**flat("process", DIFFUSER_PRESET), "sparse_infill_density": DIFFUSER_INFILL,
                                                     "sparse_infill_pattern": "zig-zag"}), encoding="utf-8")
        with ThreadPoolExecutor(a.jobs) as pool:
            done = dict(zip(files, pool.map(lambda f: measure(f, Path(tmp)), files.values())))
    # Lo que cada placa tarda de más (arranque y final), que no es de ninguna pieza
    setup = old["plate_min"] * 60 if old else statistics.median(2 * d["one"] - d["two"] for d in done.values() if "two" in d)
    pieces = {n: {"min": round(((d["two"] - setup) / 2 if "two" in d else d["one"] - setup) / 60, 1), "g": d["grams"]}
              for n, d in done.items()}
    data = {"printer": PRINTER.split(" 0.")[0], "preset": PRESET.split(" @")[0], "filament": FILAMENT.split(" @")[0],
            "diffuser_preset": DIFFUSER_PRESET.split(" @")[0], "diffuser_infill": DIFFUSER_INFILL,
            "sliced": date.today().isoformat(), "plate_min": round(setup / 60, 1),
            "pieces": dict(sorted({**(old["pieces"] if old else {}), **pieces}.items()))}
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(pieces)} piezas en {OUT}")


if __name__ == "__main__":
    main()
