/* Twinleaf Town service worker. Makes the page installable as an app.
   It never caches: the town and its agents live on your PC, so every request
   goes to the network and you always get the current version. When the PC
   cannot be reached, a short offline page explains why. */
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()));
self.addEventListener('fetch',event=>{
 if(event.request.mode!=='navigate')return;
 event.respondWith(fetch(event.request).catch(()=>new Response(
  '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Twinleaf Town</title>'+
  '<body style="font-family:system-ui;background:#10151b;color:#e9edf2;padding:2rem;line-height:1.5">'+
  '<h1 style="font-size:1.2rem">Twinleaf Town is offline</h1><p>Can\u2019t reach the town server. Check that Tailscale is connected on this device and that the PC is on with <code>serve.py</code> running.</p>'+
  '<button onclick="location.reload()" style="font:inherit;padding:.5rem 1rem">Try again</button>',
  {status:503,headers:{'Content-Type':'text/html; charset=utf-8'}})));
});
