"""Empareja cada ingrediente de la app con el producto equivalente más barato de cada súper.

Las reglas de cada ingrediente están en ingredientes.json (campo "m"):
  t  -> lo que se escribe en el buscador del súper
  r  -> palabras que tienen que salir todas
  a  -> al menos una de estas
  a2 -> y al menos una de estas otras
  x  -> si sale alguna, se descarta (vale cualquier palabra que empiece así)
  c  -> la categoría del súper tiene que tener alguna de estas (si la conocemos)
  xc -> y ninguna de estas (por ejemplo, congelados para lo fresco)
  u  -> unidad del precio que se compara: k (kilo), l (litro) o u (unidad)
  min, max -> tamaño de envase normal para una casa, en esa unidad; si no hay ninguno así,
              se acepta uno más grande (hasta 4 veces max) o más pequeño (hasta la mitad de min)
Las palabras de r, a y a2 valen en singular o plural; si acaban en * valen como principio de palabra.
"""
import re

from . import common

_cache = {}


def _re(frase, prefijo):
    clave = (frase, prefijo)
    p = _cache.get(clave)
    if p is None:
        f = common.normaliza(frase.rstrip("*="))
        if frase.endswith("*"):
            prefijo = True
        if frase.endswith("="):
            prefijo = False
        cuerpo = r"\s+".join(re.escape(w) for w in f.split())
        p = re.compile(r"(?<![a-z0-9])" + cuerpo + (r"" if prefijo else r"(?:es|s)?(?![a-z0-9])"))
        _cache[clave] = p
    return p


def _tiene(texto, frase, prefijo=False):
    return _re(frase, prefijo).search(texto) is not None


def unidad_ing(ing):
    return {"g": "k", "ml": "l", "ud": "u"}[ing["u"]]


def convierte(ref, talla, u, uo, ing):
    """Pasa €/u y tamaño en u a la unidad uo del ingrediente. Devuelve (ref, talla) o None."""
    if u == uo:
        return ref, talla
    den = ing.get("den", 1.0)
    gu = ing.get("gu")
    if {u, uo} == {"k", "l"}:
        if u == "k":   # €/kg -> €/L
            return ref * den, (talla / den if talla else 0)
        return ref / den, talla * den
    if gu:
        kg = gu / 1000.0
        if u in ("k", "l") and uo == "u":
            return ref * kg, (talla / kg if talla else 0)
        if u == "u" and uo in ("k", "l"):
            return ref / kg, talla * kg
    return None


def candidatos(filas, ing):
    m = ing.get("m") or {}
    if not m:
        return []
    uo = unidad_ing(ing)
    r, a, a2, x, c = m.get("r") or [], m.get("a") or [], m.get("a2") or [], m.get("x") or [], m.get("c") or []
    xc = m.get("xc") or []
    cp, ap = m.get("cp") or [], m.get("ap") or []   # preferidas: si alguna fila las cumple, solo esas
    lo, hi = m.get("min"), m.get("max")
    est = ing.get("e") or 0
    out = []
    for f in filas:
        nombre, precio, ref, u, talla, ruta = f[0], f[1], f[2], f[3], f[4], f[5]
        if not ref or ref <= 0:
            continue
        n = common.normaliza(nombre)
        if any(not _tiene(n, w) for w in r):
            continue
        if a and not any(_tiene(n, w) for w in a):
            continue
        if a2 and not any(_tiene(n, w) for w in a2):
            continue
        if any(_tiene(n, w, True) for w in x):
            continue
        cat = common.normaliza(ruta) if ruta else ""
        if (c or xc) and cat:
            if c and not any(_tiene(cat, w, True) for w in c):
                continue
            if xc and any(_tiene(cat, w, True) for w in xc):
                continue
        a_peso = len(f) > 8 and f[8]   # a granel: se compra la cantidad que quieras
        if a_peso and m.get("env"):
            continue   # solo envasado (una lata no se vende al peso)
        pref = (2 if cp and cat and any(_tiene(cat, w, True) for w in cp) else 0) + \
               (1 if ap and any(_tiene(n, w) for w in ap) else 0)
        cv = convierte(ref, talla, u, uo, ing)
        if not cv:
            continue
        rc, tc = cv
        if est and not (est / 4.0 <= rc <= est * 4.0):
            continue   # precio raro (mal leído o de otra cosa): mejor no usarlo
        # Nivel 0: envase de casa (entre min y max). Nivel 1: algo más grande o más pequeño
        # (packs de 6 bricks, mallas grandes...), solo si no hay ninguno de nivel 0.
        nivel = 0
        if tc and not a_peso and ((lo is not None and tc < lo - 1e-6) or (hi is not None and tc > hi + 1e-6)):
            nivel = 1
            if (lo is not None and tc < lo / 2.0 - 1e-6) or (hi is not None and tc > hi * 4.0 + 1e-6):
                continue
        if tc and a_peso and hi is not None and tc > hi * 1.5 + 1e-6:
            nivel = 1   # pieza entera enorme (un salmón de 3 kg): solo si no hay otra cosa
        if a_peso:
            precio = rc * tc if tc else rc   # lo que cuesta una pieza (Gadis da el precio del kilo)
        out.append((nivel, rc, precio, tc, f, pref))
    if out and (cp or ap):
        top = max(z[5] for z in out)
        out = [z for z in out if z[5] == top]
    out = [z[:5] for z in out]
    out.sort(key=lambda z: (z[0], z[1], z[2]))
    if out and out[0][0] == 0:
        out = [z for z in out if z[0] == 0]
    return [z[1:] for z in out]


def mejor(filas, ing):
    """[€/unidad, precio, tamaño, nombre, enlace, oferta, nº de candidatos, (envase pequeño)].

    El octavo campo, si está, es otro envase más pequeño y más barato en total
    ([precio, tamaño, nombre, enlace]) por si se necesita poca cantidad: así el plan
    semanal no compra 5 kg de patatas para una tortilla."""
    cs = candidatos(filas, ing)
    if not cs:
        return 0
    rc, precio, tc, f = cs[0]
    if len(f) > 8 and f[8]:
        # A granel: se compra lo que quieras. Envase = un kilo (o litro) y, como envase pequeño, una pieza;
        # si la pieza ya pesa casi un kilo (una calabaza entera), la pieza.
        if unidad_ing(ing) in ("k", "l") and 0 < tc < 0.75 and common.r2(rc * tc) > 0:
            return [common.r3(rc), common.r2(rc), 1.0, f[0], f[6], f[7] or "", len(cs),
                    [common.r2(rc * tc), common.r3(tc), f[0], f[6]]]
        tc = tc if tc > 0 else 1.0
        precio = rc * tc
    out = [common.r3(rc), common.r2(precio), common.r3(tc), f[0], f[6], f[7] or "", len(cs)]
    if tc:
        peq = [z for z in cs[1:] if z[2] and z[2] < tc * 0.75 and z[1] < precio - 0.01 and z[0] <= rc * 2.0]
        if peq:
            peq.sort(key=lambda z: (z[1], z[0]))
            z = peq[0]
            out.append([common.r2(z[1]), common.r3(z[2]), z[3][0], z[3][6]])
    return out


def empareja_catalogo(filas, ingredientes, log_nombre=""):
    out = [mejor(filas, ing) for ing in ingredientes]
    sin = [ing["k"] for ing, e in zip(ingredientes, out) if not e and ing.get("m")]
    if sin and log_nombre:
        common.log(f"{log_nombre}: sin pareja ({len(sin)}): " + ", ".join(sin))
    return out


def empareja_buscando(busca, ingredientes, max_peticiones=260, log_nombre=""):
    """Para súper sin catálogo completo: una búsqueda por ingrediente."""
    out, hechas = [], 0
    vistos = {}
    for ing in ingredientes:
        m = ing.get("m") or {}
        if not m:
            out.append(0)
            continue
        t = m.get("t") or ing["n"]
        filas = vistos.get(t)
        if filas is None:
            if hechas >= max_peticiones:
                out.append(0)
                continue
            hechas += 1
            try:
                filas = busca(t)
            except (common.Bloqueado, common.NoPermitido):
                raise
            except Exception as e:
                common.log(f"{log_nombre}: falla la búsqueda '{t}': {e}")
                filas = []
            vistos[t] = filas
        e = mejor(filas, ing)
        if not e and filas and log_nombre:
            common.log(f"{log_nombre}: sin pareja para {ing['k']} ('{t}'): " + "; ".join(str(f[0])[:48] for f in filas[:4]))
        out.append(e)
    return out
