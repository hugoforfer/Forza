// Vida: primero la red (para tener siempre la última versión). Si la red tarda más de 2,5 s (sin cobertura)
// o no hay conexión, se abre la copia guardada; la descarga sigue en segundo plano y queda lista para la próxima vez.
const C='acougo-v36';
const FILES=['./','index.html','manifest.webmanifest','icons/icon-180.png','icons/icon-192.png','icons/icon-512.png','salud/','salud/index.html','salud/x3/body.bin','salud/x3/alb.jpg','salud/x3/fib.png','salud/x3/nrm.jpg','salud/x3/mid.png'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(FILES)).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C&&/^(acougo|vida)-/.test(k)).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET'||new URL(r.url).origin!==location.origin)return;
 const cached=()=>caches.match(r,{ignoreSearch:true});
 const net=fetch(r,{cache:'no-cache'}).then(res=>{if(res.ok){const cp=res.clone(),pu=caches.open(C).then(c=>c.put(r,cp));try{e.waitUntil(pu)}catch(_){}}return res});
 e.waitUntil(net.catch(()=>{}));
 e.respondWith(new Promise(done=>{let sent=false;const send=x=>{if(!sent&&x){sent=true;done(x)}};
  const t=setTimeout(()=>cached().then(send),2500);
  net.then(x=>{clearTimeout(t);send(x)}).catch(()=>{clearTimeout(t);cached().then(m=>m||caches.match('index.html')).then(m=>{if(m)send(m);else if(!sent){sent=true;done(Response.error())}})})}))});
