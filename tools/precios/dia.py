"""Dia: precios de la cesta básica con el buscador JSON de www.dia.es.

Solo búsquedas de la cesta. Si la web responde con un bloqueo anti-robots,
se deja Dia para esa semana (no se esquiva).
"""
import urllib.parse

from . import common

BASE = "https://www.dia.es/api/v1/search-back/search/reduced"
WEB = "https://www.dia.es"
_U = {"LITRO": "l", "KILO": "k", "UNIDAD": "u", "DOCENA": "d"}


def busca(termino, filas=40):
    url = f"{BASE}?q={urllib.parse.quote(termino)}&page=1&page_size={filas}"
    d = common.pide(url)
    out = []
    for it in d.get("search_items") or []:
        pr = it.get("prices") or {}
        precio = common.num(pr.get("price"))
        nombre = (it.get("display_name") or "").strip()
        if precio <= 0 or not nombre:
            continue
        ref = common.num(pr.get("price_per_unit"))
        u = _U.get(str(pr.get("measure_unit") or "").upper())
        if u == "d":
            u, ref = "u", ref / 12
        tam, tu = common.tamano(nombre)
        if not u:
            u = tu or "u"
        if ref <= 0 and tam and tu == u:
            ref = precio / tam
        if ref <= 0 and u == "u":
            ref = precio
        talla = precio / ref if ref > 0 else 0
        ruta = f"{it.get('l1_category_description') or ''} > {it.get('l2_category_description') or ''}".strip(" >")
        enlace = common.enlace(it.get("url") or "", "dia.es")
        oferta = "Oferta" if common.num(pr.get("strikethrough_price")) > precio + 0.005 else ""
        out.append([nombre, common.r2(precio), common.r3(ref), u, common.r3(talla), ruta, enlace, oferta, 0])
    return out
