"""Carrefour: precios de la cesta básica con el buscador que usa su web.

carrefour.es busca con Empathy (api.empathy.co), un servicio pensado para
llamarse desde el navegador sin cuenta. Solo se hacen las búsquedas de la
cesta (unas pocas por ingrediente), no se recorre el catálogo entero.
"""
import urllib.parse

from . import common

BASE = "https://api.empathy.co/search/v1/query/carrefour/search"
WEB = "https://www.carrefour.es"
TIENDA = "005290"


def _ref(p):
    for k in ("price_per_unit", "unit_price", "price_per_measure", "pum"):
        v = p.get(k)
        if v:
            return common.num(v if not isinstance(v, str) else v.split("€")[0])
    return 0.0


def busca(termino, filas=24):
    url = (f"{BASE}?query={urllib.parse.quote(termino)}&lang=es&catalog=FOOD&rows={filas}"
           f"&start=0&store={TIENDA}&scope=desktop")
    d = common.pide(url)
    out = []
    for p in ((d.get("catalog") or {}).get("content") or []):
        nombre = common.bonito(p.get("display_name") or "", p.get("brand") or "")
        precio = common.num(p.get("active_price") or p.get("list_price"))
        if not nombre or precio <= 0 or p.get("sale_point_available") is False:
            continue
        tam, u = common.tamano(nombre)
        mu = common.normaliza(p.get("measure_unit") or "")
        ref = _ref(p)
        if not u:
            u = "k" if mu in ("kg", "kilo") else "l" if mu in ("l", "litro") else "u"
        if ref <= 0 and tam:
            ref = precio / tam
        if ref <= 0 and u == "u":
            ref, tam = precio, 1
        talla = precio / ref if ref > 0 else (tam or 0)
        enlace = common.enlace(p.get("url_for_play_service") or "", "carrefour.es")
        oferta = "Oferta" if (common.num(p.get("list_price")) > precio + 0.005) else ""
        out.append([nombre, common.r2(precio), common.r3(ref), u, common.r3(talla), p.get("section") or "", enlace, oferta, 0])
    return out
