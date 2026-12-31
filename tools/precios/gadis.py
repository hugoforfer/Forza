"""Gadis (Gadisline): catálogo completo de una tienda, sin cuenta ni contraseña.

Usa la misma API pública que la web www.gadisline.com antes de iniciar sesión
(documentada en github.com/DavidJuanes/gadis-cli, docs/api.md). Los precios
dependen de la tienda que sirve cada código postal; se miran A Coruña y Ourense.
"""
from . import common

SITE = "56df88f9-479f-4361-891e-e1864dba1ca3"
TIENDA_WEB = "891d5c1e-a7a0-4287-9ea3-30c5703a4f63"   # la que enseña la web antes de elegir código postal
CAT = "https://catalog.gadisline.com/api/v3"
STORE = "https://store.gadisline.com/api/v3"
WEB = "https://www.gadisline.com"
ZONAS = [("coruna", "A Coruña", "15001"), ("ourense", "Ourense", "32001")]
POR_PAGINA = 100


def _cab(tienda=None):
    h = {"site-id": SITE, "Time-Zone": "Europe/Madrid", "Accept-Language": "es"}
    if tienda:
        h["store-id"] = tienda
    return h


def tiendas_por_cp():
    d = common.pide(f"{STORE}/stores/postal-codes/delivery", cabeceras=_cab())
    out = {}
    for e in d.get("elements") or []:
        cp, t = str(e.get("postal_code") or ""), e.get("store_id")
        if cp and t:
            out[cp] = t
    return out


def _es(t):
    if isinstance(t, list):
        for v in t:
            if str(v.get("language", "")).upper() == "ES":
                return v.get("value") or ""
        return (t[0].get("value") or "") if t else ""
    return str(t or "")


def categorias(tienda):
    d = common.pide(f"{CAT}/catalog/categories?language=ES", cabeceras=_cab(tienda))
    rutas, nivel2 = {}, []

    def baja(cs, padre, nivel):
        for c in cs or []:
            nom = (c.get("name") or "").strip()
            ruta = f"{padre} > {nom}" if padre else nom
            rutas[c.get("id")] = ruta
            if nivel == 2:
                nivel2.append(c.get("id"))
            baja(((c.get("nested_categories") or {}).get("categories")), ruta, nivel + 1)
    baja(d.get("categories"), "", 1)
    return rutas, nivel2


def _busca(tienda, cuerpo, pagina):
    url = (f"{CAT}/catalog/products/search?page_number={pagina}&rows_per_page={POR_PAGINA}"
           f"&order_field=relevance&sort_type=asc")
    return common.pide(url, metodo="POST", cuerpo=cuerpo, cabeceras=_cab(tienda))


def productos(tienda, nivel2):
    vistos = {}
    total = None
    try:
        d = _busca(tienda, {"minimum_should_match": 1}, 0)
        total = (d.get("page") or {}).get("total_elements")
    except common.NoPermitido:
        raise
    for cid in nivel2:
        pagina = 0
        while True:
            d = _busca(tienda, {"category_ids": [cid], "minimum_should_match": 1}, pagina)
            els = d.get("elements") or []
            for p in els:
                if p.get("id"):
                    vistos[p["id"]] = p
            tp = (d.get("page") or {}).get("total_pages") or 0
            pagina += 1
            if not els or pagina >= tp or pagina > 60:
                break
    if total and len(vistos) < 0.93 * total:
        # Por si alguna categoría se escapa: una pasada por el catálogo entero.
        common.log(f"gadis: por categorías salen {len(vistos)} de {total}; repaso el catálogo entero")
        pagina = 0
        while True:
            d = _busca(tienda, {"minimum_should_match": 1}, pagina)
            els = d.get("elements") or []
            for p in els:
                if p.get("id"):
                    vistos.setdefault(p["id"], p)
            tp = (d.get("page") or {}).get("total_pages") or 0
            pagina += 1
            if not els or pagina >= tp or pagina > 200:
                break
    return list(vistos.values()), total


_UNID = {"kilo": "k", "kg": "k", "litro": "l", "l": "l", "unidad": "u", "ud": "u", "docena": "d", "metro": None}


def arregla_ref(precio, ref, u, tam, tu):
    """A veces el €/kg que da la tienda no cuadra con el envase: el orégano de 11 g a 0,44 €/kg
    (el precio del sobre) o un champú de 400 ml a 1,38 €/l. Si el tamaño del nombre dice otra cosa
    muy distinta (más del triple), manda el del nombre."""
    if not (tam and tu == u and precio > 0):
        return ref
    rn = precio / tam
    if ref <= 0 or (abs(ref - precio) < 0.006 and abs(tam - 1) > 0.05) or ref > rn * 3 or rn > ref * 3:
        return rn
    return ref


def fila(p, rutas):
    """Producto de la API -> fila compacta [nombre, precio, €/ref, ref, tamaño, ruta, enlace, oferta, peso]."""
    marca = p.get("brand_description") or ""
    nombre = common.bonito(_es(p.get("commercial_description")), marca)
    precio = common.num(p.get("price"))
    if not nombre or precio <= 0:
        return None
    ref = common.num(p.get("price_kilo_litre"))
    suf = common.normaliza(_es(p.get("price_kilo_litre_suffix"))).replace("el ", "").replace("la ", "").strip()
    u = _UNID.get(suf)
    peso = (p.get("weight") == "P")
    if peso:
        u = "k"
        ref = ref or precio
    tam, tu = common.tamano(nombre)
    if u == "d":
        u, ref = "u", ref / 12 if ref else 0
    if not u:
        u = tu or "u"
    if not peso:
        ref = arregla_ref(precio, ref, u, tam, tu)
    talla = 0.0
    if peso:
        talla = common.num(p.get("min_weight")) or 0.0
    elif ref > 0:
        talla = precio / ref
    elif tam and tu == u:
        talla = tam
    if ref <= 0 and u == "u":
        ref, talla = precio, 1.0
    cat = p.get("category") or {}
    ruta = rutas.get(cat.get("id")) or _es(cat.get("descriptions_translate")) or "Otros"
    oferta = ""
    for o in p.get("offers") or []:
        oferta = ((o.get("icon") or {}).get("name") or o.get("type") or "Oferta")[:24]
        break
    return [nombre, common.r2(precio), common.r3(ref), u, common.r3(talla), ruta,
            common.enlace(p.get("slug") or "", "gadisline.com"), oferta, 1 if peso else 0]


def catalogos():
    """Devuelve {zona: {"nombre", "tienda", "filas", "total"}} y avisos."""
    avisos = []
    try:
        cps = tiendas_por_cp()
    except (common.NoPermitido, common.Bloqueado) as e:
        raise
    except Exception as e:
        cps = {}
        avisos.append(f"no se pudo leer la lista de códigos postales: {e}")
    zonas = []
    for clave, nombre, cp in ZONAS:
        t = cps.get(cp)
        if not t:
            # El primer código postal de la provincia que tenga reparto.
            pref = cp[:2]
            cand = sorted(k for k in cps if k.startswith(pref))
            t = cps[cand[0]] if cand else TIENDA_WEB
            avisos.append(f"{cp} sin reparto; uso la tienda de {cand[0] if cand else 'la web'}")
        zonas.append((clave, nombre, cp, t))
    out, hechas = {}, {}
    for clave, nombre, cp, t in zonas:
        if t in hechas:
            out[clave] = dict(out[hechas[t]], nombre=nombre, cp=cp, igual_que=hechas[t])
            continue
        rutas, nivel2 = categorias(t)
        prods, total = productos(t, nivel2)
        filas = [f for f in (fila(p, rutas) for p in prods) if f]
        common.log(f"gadis {nombre}: {len(filas)} productos (la API dice {total})")
        out[clave] = {"nombre": nombre, "cp": cp, "tienda": t, "filas": filas, "total": total}
        hechas[t] = clave
    return out, avisos
