"""Utilidades comunes del robot de precios de Acougo.

Normas de cortesía que sigue el robot:
- Se presenta con un User-Agent honrado (AcougoPrecios) y nunca se hace pasar por un navegador.
- Antes de pedir nada lee el robots.txt de cada servidor y no entra donde no le dejan.
- Espera entre peticiones al mismo servidor y solo pasa una vez a la semana.
- Si un servidor responde con un bloqueo o un desafío anti-robots, deja ese súper y no lo esquiva.
- Solo guarda nombre, precio, tamaño y categoría: ni fotos ni descripciones.
"""
import gzip
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

UA = "AcougoPrecios/1.0 (uso personal)"
PAUSA = 0.7          # segundos mínimos entre dos peticiones al mismo servidor
PAUSA_MAX = 8.0      # si un robots.txt pide más espera que esto, se respeta y se piden menos cosas
TIEMPO = 40

_ultimo = {}
_robots = {}
_pausas = {}
estadisticas = {"peticiones": 0, "bytes": 0}


class Bloqueado(Exception):
    """El servidor no quiere robots (403, desafío, captcha...). Se deja ese súper."""


class NoPermitido(Exception):
    """El robots.txt del servidor no deja pedir esa dirección."""


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def _host(url):
    return urllib.parse.urlsplit(url).netloc


def _espera(host):
    pausa = _pausas.get(host, PAUSA)
    d = time.time() - _ultimo.get(host, 0)
    if d < pausa:
        time.sleep(pausa - d)
    _ultimo[host] = time.time()


def _lee(resp):
    raw = resp.read()
    if (resp.headers.get("Content-Encoding") or "").lower() == "gzip":
        raw = gzip.decompress(raw)
    estadisticas["bytes"] += len(raw)
    return raw.decode("utf-8", "replace")


def robots(url):
    """Devuelve el RobotFileParser del servidor de `url` (lo descarga una vez)."""
    p = urllib.parse.urlsplit(url)
    base = f"{p.scheme}://{p.netloc}"
    rp = _robots.get(base)
    if rp is not None:
        return rp
    rp = urllib.robotparser.RobotFileParser(base + "/robots.txt")
    try:
        _espera(p.netloc)
        req = urllib.request.Request(base + "/robots.txt", headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=TIEMPO) as r:
            txt = _lee(r)
        if "<html" in txt[:500].lower():
            # Algunos servidores devuelven su portada en vez de un robots.txt: se toma como "no hay robots.txt".
            rp.parse([])
            estado = "sin robots.txt (devuelve una página)"
        else:
            rp.parse(txt.splitlines())
            estado = "leído"
            # Las reglas que nos afectan quedan en el registro, para que se vea qué se respeta.
            reglas = [l.strip() for l in txt.splitlines()
                      if l.strip() and l.split(":", 1)[0].strip().lower() in ("user-agent", "disallow", "allow", "crawl-delay")]
            if reglas:
                log(f"  reglas de {p.netloc} ({len(reglas)}): " + " | ".join(reglas[:70]))
    except urllib.error.HTTPError as e:
        # Como dice la norma de los robots.txt (RFC 9309, apartado 2.3.1): si el servidor contesta
        # 4xx es que no publica robots.txt y se puede entrar; con 429, 5xx o sin respuesta no se
        # sabe qué quiere, así que no se pide nada. Si luego los datos contestan 401/403 o un
        # desafío, `pide` lanza Bloqueado y ese súper se deja: nunca se esquiva un bloqueo.
        if e.code == 429 or e.code >= 500:
            rp.parse(["User-agent: *", "Disallow: /"])
            estado = f"{e.code}: no responde bien, no pedimos nada"
        else:
            rp.parse([])
            estado = f"{e.code}: no publica robots.txt (RFC 9309: se puede entrar)"
    except Exception as e:  # sin red, DNS, tiempo...
        rp.parse(["User-agent: *", "Disallow: /"])
        estado = f"sin respuesta ({type(e).__name__}), no pedimos nada"
    cd = rp.crawl_delay(UA)
    if cd:
        _pausas[p.netloc] = max(PAUSA, float(cd))
    log(f"robots.txt de {p.netloc}: {estado}" + (f", espera {cd}s" if cd else ""))
    _robots[base] = rp
    return rp


def permitido(url):
    return robots(url).can_fetch(UA, url)


def pausa_de(url):
    robots(url)
    return _pausas.get(_host(url), PAUSA)


_DESAFIO = re.compile(r"captcha|challenge|access denied|are you a robot|cf-chl|_incapsula_|akamai|bot detection|request blocked", re.I)


def pide(url, metodo="GET", cuerpo=None, cabeceras=None, intentos=3, como="json", devolver_cabeceras=False):
    """Pide `url` con cortesía. `como` = 'json' o 'texto'."""
    if not permitido(url):
        raise NoPermitido(url)
    host = _host(url)
    h = {"User-Agent": UA, "Accept-Encoding": "gzip", "Accept-Language": "es-ES,es;q=0.9",
         "Accept": "application/json" if como == "json" else "text/html,application/xhtml+xml"}
    if cabeceras:
        h.update(cabeceras)
    datos = None
    if cuerpo is not None:
        datos = json.dumps(cuerpo).encode("utf-8")
        h.setdefault("Content-Type", "application/json")
    ultimo_error = None
    for i in range(intentos):
        _espera(host)
        estadisticas["peticiones"] += 1
        try:
            req = urllib.request.Request(url, data=datos, headers=h, method=metodo)
            with urllib.request.urlopen(req, timeout=TIEMPO) as r:
                txt = _lee(r)
                hdrs = dict(r.headers)
            if como == "json":
                try:
                    out = json.loads(txt)
                except json.JSONDecodeError:
                    if _DESAFIO.search(txt[:3000]):
                        raise Bloqueado(f"desafío anti-robots en {host}")
                    raise
            else:
                out = txt
            return (out, hdrs) if devolver_cabeceras else out
        except urllib.error.HTTPError as e:
            cuerpo_err = ""
            try:
                cuerpo_err = _lee(e)[:2000]
            except Exception:
                pass
            if e.code in (401, 403, 406, 407) or (e.code == 429 and i == intentos - 1):
                raise Bloqueado(f"{e.code} en {host}")
            if e.code in (429, 500, 502, 503, 504) and i < intentos - 1:
                time.sleep(6 * (i + 1))
                ultimo_error = e
                continue
            if _DESAFIO.search(cuerpo_err):
                raise Bloqueado(f"desafío anti-robots en {host} ({e.code})")
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            ultimo_error = e
            if i < intentos - 1:
                time.sleep(6 * (i + 1))
                continue
            raise
    raise ultimo_error or RuntimeError(url)


# ----------------------------------------------------------------- textos

def normaliza(texto):
    """Minúsculas, sin acentos y con espacios simples, para comparar nombres."""
    t = unicodedata.normalize("NFD", str(texto or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^a-z0-9ñ,.%/ ]+", " ", t.replace("ñ", "n"))
    return re.sub(r"\s+", " ", t).strip()


def bonito(nombre, marca=""):
    """'LECHE ENTERA GADIS BRIK 1 L' -> 'Leche entera Gadis brik 1 l'."""
    n = re.sub(r"\s+", " ", str(nombre or "")).strip()
    letras = [c for c in n if c.isalpha()]
    if letras and sum(c.isupper() for c in letras) / len(letras) > 0.7:
        n = n.lower()
        n = n[:1].upper() + n[1:]
        for m in re.split(r"[^\wÀ-ÿ]+", str(marca or "")):
            if len(m) > 1:
                n = re.sub(r"\b" + re.escape(m.lower()) + r"\b", m.capitalize(), n)
    return n


_U = {"kg": ("k", 1), "kilo": ("k", 1), "kilos": ("k", 1), "g": ("k", .001), "gr": ("k", .001), "grs": ("k", .001),
      "gramo": ("k", .001), "gramos": ("k", .001), "l": ("l", 1), "litro": ("l", 1), "litros": ("l", 1),
      "lt": ("l", 1), "ml": ("l", .001), "cl": ("l", .01), "dl": ("l", .1)}
_RU = r"(kg|kilos?|gramos?|grs?|g|litros?|lt|l|ml|cl|dl)\b"


def tamano(texto):
    """Saca (cantidad, unidad) de un nombre: unidad 'k' (kg), 'l' (litros) o 'u' (unidades).
    '6 x 1 l' -> (6, 'l'); 'pack 4 x 125 g' -> (0.5, 'k'); 'docena' -> (12, 'u').
    Lo de entre paréntesis suele ser el calibre ('(53-63 g) 12 unidades'): solo se mira si fuera no hay nada."""
    texto = str(texto or "")
    sin = re.sub(r"\([^)]*\)", " ", texto)
    r = _tamano(sin)
    return r if r[0] or sin == texto else _tamano(texto)


def _tamano(texto):
    t = normaliza(texto)
    # '1.000 ml' o '1,250 ml' son mil y mil doscientos cincuenta, no uno
    t = re.sub(r"(?<![\d.,])([1-9]\d{0,2})[.,](\d{3})(?=\s*(?:ml|g|grs?|gramos?)\b)", r"\1\2", t).replace(",", ".")
    t = re.sub(r"\b(\d)/(\d)\s*(kg|kilos?|l|litros?)\b", lambda m: "%s %s" % (round(int(m.group(1)) / int(m.group(2)), 4), m.group(3)) if int(m.group(2)) else m.group(0), t)
    m = re.search(r"(\d+)\s*(?:sobres?|latas?|botes?|bolsitas?|tarrinas?|unidades|uds?)?\s*x\s*(\d+(?:\.\d+)?)\s*" + _RU, t)
    if m:
        u, f = _U[m.group(3)]
        return round(int(m.group(1)) * float(m.group(2)) * f, 4), u
    # 'pack de 3 latas de 112 g', '4 botes de 400 g', '2 bandejas de 250 g'
    m = re.search(r"(\d+)\s*(?:latas?|botes?|briks?|bricks?|bandejas?|bolsas?|tarros?|envases?|botellas?|sobres?|tarrinas?|paquetes?|unidades|uds?)"
                  r"\s*de\s*(\d+(?:\.\d+)?)\s*" + _RU, t)
    if m and int(m.group(1)) > 1:
        u, f = _U[m.group(3)]
        return round(int(m.group(1)) * float(m.group(2)) * f, 4), u
    m = re.search(r"(\d+(?:\.\d+)?)\s*" + _RU, t)
    if m:
        u, f = _U[m.group(2)]
        return round(float(m.group(1)) * f, 4), u
    if re.search(r"\bdocena\b", t):
        m = re.search(r"(\d+(?:\.\d+)?)\s*docenas?", t)
        return (12 * float(m.group(1)) if m else 12), "u"
    m = re.search(r"(\d+)\s*(uds?|unidades|unid|rollos|huevos|piezas|bolsitas|capsulas|sobres|lavados)\b", t)
    if m:
        return float(m.group(1)), "u"
    return None, None


def num(x):
    try:
        if isinstance(x, str):
            x = x.replace("€", "").replace(",", ".").strip()
        v = float(x)
        return v if v == v else 0.0
    except (TypeError, ValueError):
        return 0.0


# --- Lo que viene de webs de fuera se limpia antes de publicarlo (la app además lo escapa al pintarlo) ---
_RARO = re.compile("[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff\ufff9-\ufffb]")
_RUTA = re.compile(r"^[\w.~%/+,;=:@!$&*\-]*(\?[\w.~%/+,;=:@!$&*?\-]*)?$")


def limpio(t, maximo=300):
    """Texto de una web de fuera: sin caracteres de control ni invisibles (ni los que dan la vuelta al texto),
    espacios normales y con un tope de largo."""
    t = _RARO.sub("", str(t if t is not None else ""))
    return re.sub(r"\s+", " ", t).strip()[:maximo]


def enlace(l, dominio):
    """Enlace a un producto: una ruta dentro de la web de ESE súper (o https a esa misma web, que se deja en ruta).
    Cualquier otra cosa (otra web, javascript:, data:, espacios raros...) se descarta y el producto sale sin enlace."""
    l = str(l or "").strip()
    if not l or len(l) > 300:
        return ""
    if re.match(r"^[a-z][a-z0-9+.-]*:", l, re.I):
        try:
            p = urllib.parse.urlsplit(l)
            h = (p.hostname or "").lower()
        except ValueError:
            return ""
        if p.scheme.lower() not in ("http", "https") or p.username or p.password or not (h == dominio or h.endswith("." + dominio)):
            return ""
        l = p.path + ("?" + p.query if p.query else "")
    if l.startswith("//") or "\\" in l:
        return ""
    return l if _RUTA.match(l) else ""


def sanea(o, prof=0):
    """Recorre lo que se va a publicar: textos limpios, números finitos y nada de anidar sin fin."""
    if prof > 12:
        return None
    if isinstance(o, str):
        return limpio(o)
    if isinstance(o, bool) or o is None:
        return o
    if isinstance(o, (int, float)):
        return o if o == o and o not in (float("inf"), float("-inf")) else 0
    if isinstance(o, dict):
        return {limpio(k, 80): sanea(v, prof + 1) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [sanea(v, prof + 1) for v in o]
    return limpio(o)


def r2(x):
    return round(float(x) + 1e-9, 2)


def r3(x):
    return round(float(x) + 1e-9, 3)
