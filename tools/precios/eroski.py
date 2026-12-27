"""Eroski: precios de la cesta básica con la página de búsqueda de su súper online.

No hay API: cada resultado lleva un JSON de analítica con id, nombre y precio.
Solo búsquedas de la cesta, y solo si su robots.txt las permite.
"""
import html
import json
import re
import urllib.parse

from . import common

WEB = "https://supermercado.eroski.es"


def busca(termino, filas=30):
    url = f"{WEB}/es/search/results/?q={urllib.parse.quote(termino)}&suggestionsFilter=false"
    pagina = common.pide(url, como="texto")
    out, vistos = [], set()
    marcas = list(re.finditer(r"\{&quot;event&quot;:&quot;select_item&quot;[^\"]*", pagina))
    for i, m in enumerate(marcas):
        try:
            item = json.loads(html.unescape(m.group(0)))["ecommerce"]["items"][0]
        except (ValueError, KeyError, IndexError):
            continue
        pid = str(item.get("item_id") or "")
        precio = common.num(item.get("price"))
        if not pid or pid in vistos or precio <= 0:
            continue
        vistos.add(pid)
        nombre = html.unescape(item.get("item_name") or "")
        fin = marcas[i + 1].start() if i + 1 < len(marcas) else len(pagina)
        tramo = pagina[m.end():fin]
        mr = re.search(r"1\s+(KILO|LITRO)\s+A\s+([\d.,]+)", tramo)
        granel = "compra minima" in common.normaliza(nombre)
        ref, u = 0.0, None
        if mr:
            ref = common.num(mr.group(2).replace(".", "").replace(",", "."))
            u = "k" if mr.group(1) == "KILO" else "l"
        if granel:
            ref, u = precio, u or "k"
        tam, tu = common.tamano(nombre)
        if not u:
            u = tu or "u"
        if ref <= 0 and tam and tu == u:
            ref = precio / tam
        if ref <= 0 and u == "u":
            ref = precio
        talla = precio / ref if ref > 0 else 0
        ruta = " > ".join(str(item.get(k) or "") for k in ("item_category", "item_category2") if item.get(k))
        out.append([nombre, common.r2(precio), common.r3(ref), u, common.r3(talla), ruta, pid, "", 1 if granel else 0])
        if len(out) >= filas:
            break
    return out
