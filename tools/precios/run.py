"""Robot de precios de Acougo. Se ejecuta en GitHub Actions una vez a la semana.

  python3 -m tools.precios.run --salida out

Escribe en la carpeta de salida:
  meta.json           -> fecha, qué súper ha ido bien y por qué no los demás
  cesta.json          -> precio del ingrediente equivalente más barato en cada súper
  <super>-<zona>.json -> catálogo completo (Gadis y Mercadona) para buscar en la app
"""
import argparse
import json
import os
import time
import traceback
from datetime import datetime, timezone

from . import carrefour, cesta, common, dia, eroski, gadis, mercadona

AQUI = os.path.dirname(os.path.abspath(__file__))


def guarda(ruta, datos):
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(common.sanea(datos), f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return os.path.getsize(ruta)


def catalogo_compacto(super_, zona, filas, fecha):
    cats, idx, p = [], {}, []
    for f in sorted(filas, key=lambda z: (z[5], z[0])):
        ruta = f[5]
        if ruta not in idx:
            idx[ruta] = len(cats)
            cats.append(ruta)
        p.append([f[0], f[1], f[2], f[3], f[4], idx[ruta], f[6], f[7], f[8]])
    return {"v": 1, "f": fecha, "s": super_, "z": zona, "c": cats, "p": p}


def arrastra(previo, salida, meta, cesta_out):
    """Si un súper falla esta semana, se mantienen sus precios de la última vez que fue bien."""
    if not previo or not os.path.isfile(os.path.join(previo, "meta.json")):
        return
    try:
        with open(os.path.join(previo, "meta.json"), encoding="utf-8") as f:
            pm = json.load(f)
        with open(os.path.join(previo, "cesta.json"), encoding="utf-8") as f:
            pc = json.load(f)
    except (OSError, ValueError) as e:
        common.log(f"no puedo leer los datos anteriores: {e}")
        return
    pk = pc.get("k") or []
    for nombre, v in (pm.get("s") or {}).items():
        actual = meta["s"].get(nombre)
        if (actual and actual.get("ok")) or not (v.get("ok") or v.get("f")):
            continue
        fecha_vieja = v.get("f") or pm.get("f")
        copiados = 0
        for clave in list((pc.get("s") or {}).keys()):
            if clave != nombre and not clave.startswith(nombre + "-"):
                continue
            val = pc["s"][clave]
            if isinstance(val, list):
                # Reordena por clave de ingrediente por si la lista de ingredientes ha cambiado.
                viejo = dict(zip(pk, val))
                val = [viejo.get(k, 0) for k in cesta_out["k"]]
            cesta_out["s"][clave] = val
            if clave in (pm.get("z") or {}):
                meta["z"][clave] = pm["z"][clave]
            src = os.path.join(previo, f"{clave}.json")
            if os.path.isfile(src):
                try:
                    with open(src, encoding="utf-8") as f:
                        guarda(os.path.join(salida, f"{clave}.json"), json.load(f))
                except (OSError, ValueError) as e:
                    common.log(f"{clave}: el catálogo anterior no se puede leer ({e}); no lo copio")
            copiados += 1
        if copiados:
            meta["s"][nombre] = dict(actual or {"ok": False, "motivo": "no se ha probado"}, ok=False,
                                     f=fecha_vieja, viejo=True)
            common.log(f"{nombre}: esta semana no; mantengo los precios del {fecha_vieja}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", default="out")
    ap.add_argument("--solo", default="", help="lista de súper separados por comas (para probar)")
    ap.add_argument("--previo", default="", help="carpeta con los datos de la semana anterior")
    args = ap.parse_args()
    os.makedirs(args.salida, exist_ok=True)
    with open(os.path.join(AQUI, "ingredientes.json"), encoding="utf-8") as f:
        ING = json.load(f)["ingredientes"]
    solo = set(filter(None, args.solo.split(",")))
    fecha = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    meta = {"v": 1, "f": fecha, "ua": common.UA, "s": {}, "z": {}}
    cesta_out = {"v": 1, "f": fecha, "k": [i["k"] for i in ING], "s": {}}

    def con_catalogo(nombre, mod):
        t0 = time.time()
        try:
            cats, avisos = mod.catalogos()
            for zona, d in cats.items():
                clave = f"{nombre}-{zona}"
                if d.get("igual_que"):
                    meta["z"][clave] = {"igual": f"{nombre}-{d['igual_que']}", "cp": d.get("cp"), "n": d.get("nombre")}
                    cesta_out["s"][clave] = f"{nombre}-{d['igual_que']}"
                    continue
                tam = guarda(os.path.join(args.salida, f"{clave}.json"),
                             catalogo_compacto(nombre, zona, d["filas"], fecha))
                cesta_out["s"][clave] = cesta.empareja_catalogo(d["filas"], ING, log_nombre=clave)
                hits = sum(1 for z in cesta_out["s"][clave] if z)
                meta["z"][clave] = {"n": d.get("nombre"), "cp": d.get("cp"), "productos": len(d["filas"]),
                                    "api": d.get("total"), "kb": round(tam / 1024), "cesta": hits}
                common.log(f"{clave}: {len(d['filas'])} productos, {hits}/{len(ING)} ingredientes emparejados")
            meta["s"][nombre] = {"ok": True, "seg": round(time.time() - t0), "avisos": avisos}
        except common.NoPermitido as e:
            meta["s"][nombre] = {"ok": False, "motivo": "robots", "detalle": str(e)}
        except common.Bloqueado as e:
            meta["s"][nombre] = {"ok": False, "motivo": "bloqueo", "detalle": str(e)}
        except Exception as e:
            traceback.print_exc()
            meta["s"][nombre] = {"ok": False, "motivo": "error", "detalle": f"{type(e).__name__}: {e}"[:300]}

    def con_busqueda(nombre, mod):
        t0 = time.time()
        try:
            # Primero una búsqueda de prueba: si no dejan, no se insiste.
            prueba = mod.busca("leche")
            if not prueba:
                raise RuntimeError("la búsqueda de prueba no devuelve nada")
            res = cesta.empareja_buscando(mod.busca, ING, log_nombre=nombre)
            cesta_out["s"][nombre] = res
            hits = sum(1 for z in res if z)
            meta["z"][nombre] = {"n": "", "cesta": hits}
            meta["s"][nombre] = {"ok": True, "seg": round(time.time() - t0)}
            common.log(f"{nombre}: {hits}/{len(ING)} ingredientes emparejados")
        except common.NoPermitido as e:
            meta["s"][nombre] = {"ok": False, "motivo": "robots", "detalle": str(e)}
        except common.Bloqueado as e:
            meta["s"][nombre] = {"ok": False, "motivo": "bloqueo", "detalle": str(e)}
        except Exception as e:
            traceback.print_exc()
            meta["s"][nombre] = {"ok": False, "motivo": "error", "detalle": f"{type(e).__name__}: {e}"[:300]}

    for nombre, mod in (("gadis", gadis), ("mercadona", mercadona)):
        if not solo or nombre in solo:
            con_catalogo(nombre, mod)
    for nombre, mod in (("carrefour", carrefour), ("dia", dia), ("eroski", eroski)):
        if not solo or nombre in solo:
            con_busqueda(nombre, mod)

    for nombre, v in meta["s"].items():
        if v.get("ok"):
            v["f"] = fecha
    arrastra(args.previo, args.salida, meta, cesta_out)

    meta["peticiones"] = common.estadisticas["peticiones"]
    meta["mb"] = round(common.estadisticas["bytes"] / 1e6, 1)
    guarda(os.path.join(args.salida, "cesta.json"), cesta_out)
    guarda(os.path.join(args.salida, "meta.json"), meta)
    common.log(json.dumps(meta, ensure_ascii=False, indent=1))
    ok = [k for k, v in meta["s"].items() if v.get("ok")]
    if not ok:
        raise SystemExit("ningún súper ha ido bien")


if __name__ == "__main__":
    main()
