#!/usr/bin/env python3
# Política de seguridad de contenido (CSP) y referrer en cada página de Acougo (desde la v40).
#
# OJO: cada página solo deja ejecutar SU código, reconocido por su huella (sha256).
# Si cambias el <script> de cualquier página y no vuelves a ejecutar esto, esa página se queda EN BLANCO.
#   python3 tools/seguridad/csp.py              -> recalcula las huellas y reescribe las etiquetas <meta>
#   python3 tools/seguridad/csp.py --comprobar  -> solo comprueba (sale con error si alguna no coincide)
# El código de cada página va con su huella sha256: si alguien consigue colar un <script> o un onclick=, el navegador no lo ejecuta.
# GitHub Pages no deja poner cabeceras, así que va en <meta>. (frame-ancestors no funciona en <meta>: el anti-iframe va en el propio código.)
import re,hashlib,base64,os,sys
R=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..')+os.sep
CHECK='--comprobar' in sys.argv
MAL=[]
def h256(js):return "'sha256-"+base64.b64encode(hashlib.sha256(js.encode('utf-8')).digest()).decode()+"'"
def scripts(s):
    a=[m.group(1) for m in re.finditer(r'<script>(.*?)</script>',s,re.S)]
    assert len(a)==len(re.findall(r'<script\b',s)),'hay scripts con atributos'
    return a
def put(path,csp):
    s=open(R+path).read()
    s=re.sub(r'<meta http-equiv="Content-Security-Policy" content="[^"]*">\n','',s);s=re.sub(r'<meta name="referrer" content="[^"]*">\n','',s)
    assert not re.search(r'\son[a-z]+\s*=\s*["\']',s.split('<script>')[0]),('onX= en el HTML',path)
    meta=f'<meta http-equiv="Content-Security-Policy" content="{csp}">\n<meta name="referrer" content="strict-origin-when-cross-origin">\n'
    i=s.index('<meta charset="utf-8">')+len('<meta charset="utf-8">')
    if s[i]=='\n':i+=1
    s=s[:i]+meta+s[i:]
    # la CSP tiene que quedar DENTRO del <head>, con solo etiquetas de cabecera antes (si no, el navegador la ignora)
    assert re.match(r'(?s)<!DOCTYPE html>\s*<html[^>]*>\s*<head>\s*(?:<meta [^<>]*>\s*|<title>[^<]*</title>\s*|<link [^<>]*>\s*)*<meta http-equiv="Content-Security-Policy"',s),('CSP fuera del head',path)
    assert re.search(r'(?s)<meta name="referrer" content="strict-origin-when-cross-origin">\n<(?:meta|title|link|style|script)[\s>]',s),('etiqueta rota tras el referrer',path)
    if CHECK:
        if s!=open(R+path).read():MAL.append(path)
    else:open(R+path,'w').write(s)
    return s
BASE="object-src 'none'; base-uri 'none'; form-action 'none'"
# Acougo
s=open(R+'acougo/index.html').read();sh=' '.join(h256(x) for x in scripts(s));assert len(scripts(s))==1
put('acougo/index.html',"default-src 'self'; script-src 'self' "+sh+"; style-src 'self' 'unsafe-inline'; "
 "img-src 'self' data: blob: https://*.googleusercontent.com; "
 "connect-src 'self' https://www.googleapis.com https://securetoken.googleapis.com https://identitytoolkit.googleapis.com https://firestore.googleapis.com https://oauth2.googleapis.com https://raw.githubusercontent.com https://api.open-meteo.com https://geocoding-api.open-meteo.com; "
 "frame-src 'self'; worker-src 'self'; manifest-src 'self'; font-src 'self' data:; media-src 'self' blob: data:; "+BASE)
# Salud (dentro de Acougo o sola)
s=open(R+'acougo/salud/index.html').read();sh2=' '.join(h256(x) for x in scripts(s));assert len(scripts(s))==1
put('acougo/salud/index.html',"default-src 'self'; script-src 'self' "+sh2+"; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
 "connect-src 'self'; frame-src 'none'; worker-src 'self'; manifest-src 'self'; font-src 'self' data:; media-src 'self' blob: data:; "+BASE)
# Páginas sin código
for p in ['acougo/inicio.html','acougo/privacidad.html']:
    assert '<script' not in open(R+p).read(),p
    put(p,"default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; "+BASE)
# La antigua dirección de Vida (solo un aviso de mudanza)
s=open(R+'vida/index.html').read();sh3=' '.join(h256(x) for x in scripts(s))
put('vida/index.html',"default-src 'none'; script-src "+sh3+"; style-src 'unsafe-inline'; img-src 'self' data:; worker-src 'self'; manifest-src 'self'; "+BASE)
if CHECK:
    if MAL:sys.exit('La CSP no está al día en: '+', '.join(MAL)+'  ->  ejecuta: python3 tools/seguridad/csp.py')
    print('CSP al día en las 5 páginas')
else:print('CSP puesta:',sh[:20],sh2[:20],sh3[:20])
