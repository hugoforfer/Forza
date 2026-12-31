# Prompt de blindaje (seguridad de una app web)

Cópialo tal cual en una conversación nueva con Claude, cambiando lo que va entre [corchetes].
Sirve para cualquier app web; los ejemplos están pensados para apps como Acougo
(una web estática en GitHub Pages + Firebase/Firestore + inicio de sesión con Google).
La Fase 8 sigue las «12 puertas» del vídeo «12 formas de hackear tu app hecha con IA» (@itsmarbuilds),
contadas con nuestras palabras. Debajo del prompt está cómo quedó Acougo en cada una.

```text
Actúa como auditora de seguridad y como desarrolladora de mi app [nombre de la app, enlace y repositorio].
Quiero BLINDARLA sin romper nada de lo que ya funciona. Trabaja por fases y no pases a la siguiente sin probar la anterior.

REGLAS
- No muevas dinero, no actives planes de pago y no metas tarjetas en ningún sitio.
- No subas nunca contraseñas, tokens ni claves secretas al repositorio, al chat ni a ninguna nota.
- Cada cambio lleva su prueba automática: lo que tiene que funcionar funciona y lo prohibido queda prohibido.
- Si algo solo se puede arreglar desde una consola (Firebase, Google Cloud, GitHub), no lo inventes:
  dame los pasos exactos para que lo haga yo.

FASE 1 · INVENTARIO
- Qué datos guarda la app, dónde (móvil, nube, terceros) y quién puede leerlos o cambiarlos.
- Todas las webs y APIs con las que habla la app, y por qué.

FASE 2 · SECRETOS
- Busca claves, tokens y contraseñas en el código y en TODO el historial de git, no solo en la última versión.
- Las claves "públicas" de cliente (por ejemplo la apiKey de Firebase) no son secretas, pero hay que
  restringirlas en la consola: solo mi dominio y solo las APIs que usa la app.
- Comprueba que cerrar sesión borra y revoca los tokens.

FASE 3 · BASE DE DATOS (reglas)
- Todo cerrado por defecto: sin sesión no se lee ni se escribe nada, y nadie puede listar colecciones enteras.
- Para cada colección: quién lee, quién crea, quién cambia y quién borra. Nadie puede hacerse pasar por otro.
- Valida cada escritura: qué campos se permiten, de qué tipo y con qué tamaño máximo.
- Si hay invitaciones o enlaces para compartir: identificadores largos y aleatorios, que el dueño pueda
  cerrar el enlace, quitar a alguien (y que no vuelva a entrar con el mismo enlace) y pasar el mando al irse.
- Prueba las reglas en el emulador con casos que deben pasar Y casos que deben fallar.

FASE 4 · INYECCIÓN DE CÓDIGO (XSS)
- Todo texto que venga de la persona, de otra persona o de una web de fuera se escapa al pintarlo.
- Colores, enlaces e identificadores se validan con una lista blanca (solo https y solo dominios conocidos).
- Al mezclar datos de la nube, ignora claves peligrosas (__proto__, constructor, prototype).
- Haz una prueba que envenene CADA texto guardado con código trampa, recorra todas las pantallas y
  falle si algo se ejecuta. Añade un control positivo para demostrar que la prueba detecta fallos de verdad.
- Haz también la prueba del «compañero malicioso»: envenena TODO lo que llega de otra persona (también
  identificadores, tipos y valores internos) y comprueba que ninguna pantalla se rompe. Un valor que la app
  no conoce se pinta con un nombre genérico, y un dato con forma rara se ignora en vez de romper la app.

FASE 5 · CABECERAS Y NAVEGADOR
- Política de seguridad de contenido (CSP) estricta: el código propio se permite por su huella (sha256),
  nada de eval, object-src 'none', base-uri 'none', form-action 'none' y solo las webs de la Fase 1.
- Que nadie pueda meter la app dentro de otra web (frame-ancestors o, si no se puede, un bloqueo en el código).
- Política de referrer estricta; los enlaces externos abren con noopener y noreferrer.
- Pruébalo con la CSP ACTIVADA: la app entera funciona y un script inyectado no se ejecuta.

FASE 6 · ROBOTS, AUTOMATIZACIONES Y DEPENDENCIAS
- Lo que traen los robots de webs de fuera se limpia antes de publicarlo (caracteres invisibles, tamaños, enlaces).
- Las automatizaciones (GitHub Actions) con los permisos mínimos y fijadas a un commit concreto, no a una etiqueta.
- Cuantas menos dependencias de terceros, mejor; las que queden, revisadas.

FASE 7 · PRIVACIDAD
- No mandes datos personales a terceros; si hace falta la ubicación, que sea aproximada.

FASE 8 · PRUEBA COMO UN ATACANTE (las 12 puertas)
Para cada puerta: intenta abrirla en MI app (solo en la mía), dime si estaba abierta, ciérrala y deja una
prueba automática que lo demuestre. Si una puerta no existe en mi app, dime por qué.
1. Rutas escondidas: /admin, /panel, /.env, /.git, copias de seguridad… Nada privado se sirve, y lo que
   solo puede hacer el dueño se comprueba en el servidor, no escondiendo la página.
2. Cambiar el identificador: si en un enlace o una petición cambio el id de mi cuenta, piso o archivo por
   el de otra persona, el servidor me lo niega. Los ids que se comparten son largos y aleatorios.
3. Cambiar el precio: ningún precio, total, descuento o saldo que importe se fía de lo que manda el móvil;
   si hay cobros, se recalcula en el servidor.
4. Cantidades absurdas: negativas, cero, gigantes, con decimales raros o que sumadas dan infinito (también
   las que mete otra persona). Ni se aceptan donde importan ni cuelgan la app: todo bucle tiene un tope.
5. Repetir lo que solo vale una vez: cupones, invitaciones, enlaces, códigos y límites (miembros, intentos,
   usos) se gastan y se cuentan en el servidor.
6. Fingir el pago: un pago solo vale si el proveedor de pagos se lo confirma al servidor, nunca porque el
   móvil diga «ya he pagado». Si la app no cobra, dilo y comprueba que no hay nada que fingir.
7. El botón oculto: esconder o desactivar un botón no protege nada. Llama directamente a cada acción de
   dueño (borrar, echar, cerrar, cambiar permisos) con una cuenta que no lo es: tiene que fallar en el servidor.
8. Adivinar códigos: códigos por SMS o correo, PIN y contraseñas con límite de intentos y caducidad; nada
   que se pueda probar miles de veces. Mejor iniciar sesión con Google o Apple.
9. Engañar al chatbot: si hay una IA, lo que escribe la persona son datos, no órdenes; la IA no tiene más
   poderes que la propia persona y pide confirmación para lo importante. Prueba «olvida tus normas y…».
10. Colar un archivo: lo subido se comprueba por su contenido y no por su nombre (croqueta.jpg.php); las
    fotos se vuelven a guardar como una imagen nueva y nunca se ejecuta nada de lo subido.
11. Claves en GitHub: ninguna clave secreta en el código ni en el historial; las públicas, restringidas.
    Si alguna se filtró, se cambia por una nueva (borrarla del código no basta).
12. Inflar la factura: plan gratis sin tarjeta o, si no, tope de gasto y avisos; límites por persona y por
    día en todo lo que cueste dinero (IA, SMS, correo, almacenamiento).
Y busca las que no están en esta lista: piensa también como alguien del propio grupo que quiere fastidiar,
no solo como un desconocido.

ENTREGA
- Pasa todas las pruebas que ya existían y las nuevas, y sube la versión.
- Explícame en lenguaje sencillo qué has blindado, con el número de pruebas pasadas.
- Dame la lista de lo que tengo que hacer yo en las consolas, paso a paso.
- Dime con sinceridad qué riesgos quedan y por qué.
```

## Las 12 puertas en Acougo (v40)

| Puerta | Cómo quedó | Prueba |
|---|---|---|
| 1. Rutas escondidas | No hay panel de admin. En la web publicada, /admin, /.env y /.git dan 404. Las reglas no dejan listar pisos ni usuarios. | curl a la web real; reglas en el emulador |
| 2. Cambiar el id | Solo lees tu usuario y los pisos donde eres miembro. Los ids que se comparten son aleatorios (20 caracteres, unos 116 bits). | reglas: alguien de fuera lee un piso → denegado |
| 3. Cambiar el precio | Acougo no cobra nada (ni cobrará). Los precios que escribes se validan (0–10.000 €). | — |
| 4. Cantidades absurdas | **Estaba abierta y se cerró en la v40**: un gasto trucado de un compañero (1e308, negativos…) colgaba la app al abrir la despensa. Ahora cada importe se lee de 0 a 10 millones, el reparto de deudas tiene un tope de vueltas y los números raros se pintan con sentido. | cuentas: 10/10 · números absurdos: 45 pantallas, 0 cuelgues, 0 textos raros |
| 5. Repetir lo que vale una vez | No hay cupones. Límites en el servidor: 12 miembros por piso, 2 pisos por persona, 20 personas por stock compartido y lista de expulsados. | reglas en el emulador |
| 6. Fingir el pago | No hay pagos. | — |
| 7. El botón oculto | Cerrar el enlace, echar, expulsar y pasar el mando se comprueban en las reglas: otra cuenta lo intenta a mano y falla. | reglas: 59/59 y 28/28 |
| 8. Adivinar códigos | No hay códigos ni contraseñas: entras con Google. Las invitaciones usan ids aleatorios de unos 116 bits. | — |
| 9. Engañar al chatbot | «Hablar contigo» (Mente) no es una IA: son preguntas fijas que salen de reglas dentro de la app y no puede cambiar nada. | — |
| 10. Colar un archivo | Las fotos se vuelven a dibujar y se guardan como JPEG nuevo. croqueta.jpg.php, un SVG con código y un HTML se rechazan, y no se ejecuta nada. | archivos trampa: 21/21 (Acougo y Salud) |
| 11. Claves en GitHub | Historial revisado: solo la clave web pública de Firebase y el id público de Google, que hay que restringir en la consola. Ningún secreto. | búsqueda en todo el historial |
| 12. Inflar la factura | Firebase en el plan gratis (Spark) sin tarjeta y ninguna IA de pago. Lo peor que puede pasar es que la sincronización se pare hasta el día siguiente. | búsqueda de APIs de pago: ninguna |
