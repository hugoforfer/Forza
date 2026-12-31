"""Mercadona: catálogo completo de la tienda online (tienda.mercadona.es).

Es la API JSON que usa la propia web: categorías y, dentro de cada una, sus
productos con precio y precio por kilo o litro. Los precios dependen del
almacén que sirve cada código postal; se pregunta por A Coruña y Ourense.
"""
from . import common

BASE = "https://tienda.mercadona.es/api"
WEB = "https://tienda.mercadona.es"
ZONAS = [("coruna", "A Coruña", "15001"), ("ourense", "Ourense", "32001")]


# Si el robots.txt no deja preguntar por el código postal, se usa el almacén de la zona.
# Mercadona no publica ese mapa; para Galicia la tienda online sirve desde el bloque central
# (mad1), igual que en github.com/Pablixtico/supermercados (src/Geo/MercadonaWarehouses.php).
# Las diferencias entre almacenes son de céntimos.
ALMACEN_PROVINCIA = {"15": "mad1", "27": "mad1", "32": "mad1", "36": "mad1"}


def almacen(cp):
    """El almacén (wh) que sirve un código postal, como hace la web al escribirlo."""
    url = f"{BASE}/postal-codes/actions/change-pc/"
    if not common.permitido(url):
        wh = ALMACEN_PROVINCIA.get(cp[:2], "mad1")
        common.log(f"mercadona: su robots.txt no deja preguntar por el código postal; uso el almacén {wh}")
        return wh
    _, h = common.pide(f"{BASE}/postal-codes/actions/change-pc/", metodo="POST",
                       cuerpo={"new_postal_code": cp}, cabeceras={"Accept": "application/json"},
                       como="texto", devolver_cabeceras=True)
    for k, v in h.items():
        if k.lower() == "x-customer-wh":
            return v
    return None


_REF = {"kg": "k", "l": "l", "ud": "u", "docena": "d", "dc": "d", "100 ml": "c", "100 g": "g"}


def fila(p, ruta):
    pi = p.get("price_instructions") or {}
    nombre = (p.get("display_name") or "").strip()
    precio = common.num(pi.get("unit_price"))
    if not nombre or precio <= 0:
        return None
    ref = common.num(pi.get("reference_price")) or common.num(pi.get("bulk_price"))
    u = _REF.get(common.normaliza(pi.get("reference_format") or ""), None)
    if u == "d":
        u, ref = "u", ref / 12
    elif u == "c":
        u, ref = "l", ref * 10
    elif u == "g":
        u, ref = "k", ref * 10
    us = common.num(pi.get("unit_size"))
    sf = common.normaliza(pi.get("size_format") or "")
    tu = int(common.num(pi.get("total_units")) or 0)
    talla = 0.0
    if us > 0:
        f = {"kg": 1, "g": .001, "l": 1, "ml": .001, "cl": .01, "ud": 1}.get(sf, 1)
        talla = us * f * (tu if tu > 1 and sf != "ud" else 1)
    if not u:
        u = "k" if sf in ("kg", "g") else "l" if sf in ("l", "ml", "cl") else "u"
    if ref <= 0 and talla > 0:
        ref = precio / talla
    if ref > 0 and talla <= 0:
        talla = precio / ref
    peso = 1 if (pi.get("approx_size") or pi.get("selling_method") == 2) else 0
    envase = (p.get("packaging") or "").strip()
    if us > 0:
        tx = f"{us:g} {pi.get('size_format') or ''}".strip()
        if tu > 1 and sf != "ud":
            tx = f"{tu} x {tx}"
        envase = f"{envase} {tx}".strip()
    if envase and envase.lower() not in nombre.lower():
        nombre = f"{nombre} · {envase}"
    enlace = ""
    su = p.get("share_url") or ""
    if "/product/" in su:
        enlace = su.split("/product/", 1)[1]
    elif p.get("id"):
        enlace = str(p["id"])
    enlace = common.enlace(enlace, "mercadona.es")
    oferta = "Ha bajado" if pi.get("price_decreased") else ""
    return [nombre, common.r2(precio), common.r3(ref), u, common.r3(talla), ruta, enlace, oferta, peso]


def catalogo(wh=None):
    q = "?lang=es" + (f"&wh={wh}" if wh else "")
    d = common.pide(f"{BASE}/categories/{q}")
    filas, vistos = [], set()
    for top in d.get("results") or []:
        for sub in top.get("categories") or []:
            try:
                s = common.pide(f"{BASE}/categories/{sub['id']}/{q}")
            except common.NoPermitido:
                raise
            except common.Bloqueado:
                raise
            except Exception as e:
                common.log(f"mercadona: falla la categoría {sub.get('name')}: {e}")
                continue
            for sec in s.get("categories") or []:
                ruta = f"{top.get('name')} > {sub.get('name')} > {sec.get('name')}"
                for p in sec.get("products") or []:
                    if p.get("id") in vistos:
                        continue
                    vistos.add(p.get("id"))
                    f = fila(p, ruta)
                    if f:
                        filas.append(f)
    return filas


def catalogos():
    avisos, out, hechos = [], {}, {}
    for clave, nombre, cp in ZONAS:
        wh = None
        try:
            wh = almacen(cp)
        except (common.NoPermitido, common.Bloqueado):
            raise
        except Exception as e:
            avisos.append(f"no sé qué almacén sirve {cp}: {e}")
        k = wh or "-"
        if k in hechos:
            out[clave] = dict(out[hechos[k]], nombre=nombre, cp=cp, igual_que=hechos[k])
            continue
        filas = catalogo(wh)
        common.log(f"mercadona {nombre} (almacén {wh}): {len(filas)} productos")
        if wh and not common.permitido(f"{BASE}/postal-codes/actions/change-pc/"):
            avisos.append(f"precios del almacén {wh} de la tienda online (pueden variar unos céntimos en tu tienda)")
        out[clave] = {"nombre": nombre, "cp": cp, "tienda": wh or "", "filas": filas, "total": len(filas)}
        hechos[k] = clave
    return out, avisos
