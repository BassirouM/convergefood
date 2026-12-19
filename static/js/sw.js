/* Service worker de « Plans d'engagement ConvergeFood ».
   Servi par Django à l'adresse /sw.js : les mots entre doubles soulignés sont remplacés à l'envoi.
   - fichiers statiques (styles, script, polices, icônes) : cache d'abord ;
   - pages : réseau d'abord, puis la dernière copie gardée, puis la page « Hors ligne » ;
   - jamais de cache pour les envois (POST) ni pour les adresses de NEVER_CACHED ;
   - un envoi de formulaire qui ne passe pas faute de réseau est gardé, puis renvoyé (boîte d'envoi, en bas) ;
   - une nouvelle version s'installe sans rien demander : les pages gardées ne dépendent pas de la version,
     et les fichiers de la version précédente restent, pour que ces pages gardent leur mise en page hors ligne. */
"use strict";

var VERSION = "__VERSION__";
var STATIC_PREFIX = "convergefood-static-";
var STATIC_CACHE = STATIC_PREFIX + VERSION;
var PAGES_CACHE = "convergefood-pages";
var STATIC_VERSIONS_KEPT = 2;  /* la version installée et la précédente */
var INSTALLED_AT = "/__installe-le__";  /* date d'installation, rangée dans le cache de chaque version */
var OFFLINE_URL = "__OFFLINE_URL__";
var PRECACHE = __PRECACHE__;
var NEVER_CACHED = __NEVER_CACHED__;
var START_FALLBACKS = __START_FALLBACKS__;
var KEEP = { ignoreVary: true };  /* copies propres à cet appareil, effacées à la déconnexion */

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(STATIC_CACHE)
      .then(function (cache) {
        /* Sans les cookies du compte : ces pages et fichiers sont les mêmes pour tous, rien du compte n'y est gardé. */
        return cache.addAll(PRECACHE.map(function (url) { return new Request(url, { credentials: "omit" }); }))
          .then(function () { return cache.put(INSTALLED_AT, new Response(String(Date.now()))); });
      })
      .then(function () { return self.skipWaiting(); })
  );
});

function installedAt(name) {
  return caches.open(name)
    .then(function (cache) { return cache.match(INSTALLED_AT); })
    .then(function (found) { return found ? found.text() : "0"; })
    .then(function (text) { return { name: name, at: Number(text) || 0 }; });
}

/* Les versions plus anciennes que la précédente, et les caches des pages des versions d'avant R22. */
function outdatedCaches() {
  return caches.keys().then(function (names) {
    var ours = names.filter(function (name) { return name.indexOf("convergefood-") === 0; });
    var older = ours.filter(function (name) { return name.indexOf(STATIC_PREFIX) === 0 && name !== STATIC_CACHE; });
    var stale = ours.filter(function (name) { return name.indexOf(STATIC_PREFIX) !== 0 && name !== PAGES_CACHE; });
    return Promise.all(older.map(installedAt)).then(function (found) {
      found.sort(function (a, b) { return b.at - a.at; });
      return found.slice(STATIC_VERSIONS_KEPT - 1).map(function (item) { return item.name; }).concat(stale);
    });
  });
}

self.addEventListener("activate", function (event) {
  event.waitUntil(
    outdatedCaches().then(function (names) {
      return Promise.all(names.map(function (name) { return caches.delete(name); }));
    }).then(function () { return self.clients.claim(); })
  );
});

function neverCached(url) {
  return NEVER_CACHED.some(function (prefix) { return url.pathname.indexOf(prefix) === 0; });
}

function staticFirst(request) {
  return caches.match(request, KEEP).then(function (cached) {
    return cached || fetch(request).then(function (response) {
      if (response.ok) {
        var copy = response.clone();
        caches.open(STATIC_CACHE).then(function (cache) { cache.put(request, copy); });
      }
      return response;
    });
  });
}

function keptPage(request) {
  return caches.open(PAGES_CACHE).then(function (cache) {
    var path = new URL(request.url).pathname;
    var candidates = [request].concat(path === "/" ? START_FALLBACKS : []);
    return candidates.reduce(function (found, candidate) {
      return found.then(function (response) { return response || cache.match(candidate, KEEP); });
    }, Promise.resolve(undefined));
  });
}

/* Une page servie depuis le cache affiche le bandeau « Hors ligne : données du … », même quand le
   téléphone se croit connecté (Wi-Fi sans Internet, serveur injoignable). */
function markKept(response) {
  return response.text().then(function (html) {
    return new Response(html.replace("data-offline hidden", "data-offline data-kept"), {
      status: response.status, statusText: response.statusText, headers: response.headers
    });
  });
}

function networkFirst(request) {
  return fetch(request).then(function (response) {
    var type = response.headers.get("Content-Type") || "";
    if (response.ok && !response.redirected && type.indexOf("text/html") === 0) {
      var copy = response.clone();
      caches.open(PAGES_CACHE).then(function (cache) { cache.put(request, copy); });
    }
    return response;
  }).catch(function () {
    return keptPage(request).then(function (response) {
      return response ? markKept(response) : caches.match(OFFLINE_URL, KEEP);
    });
  });
}

self.addEventListener("fetch", function (event) {
  var request = event.request;
  if (request.method === "POST" && request.mode === "navigate") {  /* envoi d'un formulaire */
    var target = new URL(request.url);
    if (target.origin === self.location.origin && !neverCached(target)) { event.respondWith(postOrKeep(request)); }
    return;
  }
  if (request.method !== "GET") { return; }
  var url = new URL(request.url);
  if (url.origin !== self.location.origin || neverCached(url)) { return; }
  if (url.pathname.indexOf("/static/") === 0) {
    event.respondWith(staticFirst(request));
  } else if (request.mode === "navigate") {
    event.respondWith(networkFirst(request));
  }
});

/* Boîte d'envoi. Un formulaire qui porte un numéro d'envoi (champs « envoi » et « envoi_compte »,
   core/once.py) et qui ne peut pas partir faute de réseau est gardé sur le téléphone (IndexedDB). Il part dès
   qu'une page de l'application est ouverte par le même compte avec du réseau : jamais sous un autre compte.
   Le numéro d'envoi fait qu'il n'est enregistré qu'une fois, même s'il était en fait arrivé. */
var OUTBOX_DB = "convergefood-envois";
var OUTBOX_STORE = "envois";
var KEPT_URL = "__KEPT_URL__";
var LOGIN_PATH = "__LOGIN_PATH__";

function outbox(mode, action) {
  return new Promise(function (resolve, reject) {
    var opening = indexedDB.open(OUTBOX_DB, 1);
    opening.onupgradeneeded = function () { opening.result.createObjectStore(OUTBOX_STORE, { keyPath: "key" }); };
    opening.onerror = function () { reject(opening.error); };
    opening.onsuccess = function () {
      var db = opening.result;
      var transaction = db.transaction(OUTBOX_STORE, mode);
      var asked = action(transaction.objectStore(OUTBOX_STORE));
      transaction.oncomplete = function () { db.close(); resolve(asked ? asked.result : undefined); };
      transaction.onerror = function () { db.close(); reject(transaction.error); };
    };
  });
}

function tellPages(message) {
  return self.clients.matchAll({ includeUncontrolled: true, type: "window" }).then(function (pages) {
    pages.forEach(function (page) { page.postMessage(message); });
  });
}

function keep(copy) {
  return copy.clone().formData().then(function (fields) {
    var key = fields.get("envoi");
    var user = fields.get("envoi_compte");
    if (!key || !user) { return false; }
    return copy.arrayBuffer().then(function (body) {
      var item = {
        key: String(key), user: String(user), url: copy.url, body: body,
        type: copy.headers.get("Content-Type") || "", savedAt: Date.now(), state: "attente"
      };
      return outbox("readwrite", function (store) { return store.put(item); }).then(function () {
        return tellPages({ type: "envois" }).then(function () { return true; });
      });
    });
  });
}

function postOrKeep(request) {
  var copy = request.clone();
  return fetch(request).catch(function () {
    return keep(copy).catch(function () { return false; }).then(function (kept) {
      return caches.match(kept ? KEPT_URL : OFFLINE_URL, KEEP);
    });
  });
}

function sendOne(item) {
  return fetch(item.url, {
    method: "POST", body: item.body, headers: { "Content-Type": item.type }, credentials: "same-origin"
  }).then(function (response) {
    if (new URL(response.url).pathname.indexOf(LOGIN_PATH) === 0) { return "connexion"; }  // on attend la reconnexion
    if (response.redirected && response.ok) { return "envoye"; }
    if (response.status >= 500) { return "plus-tard"; }
    return "refuse";  // formulaire renvoyé avec des erreurs ou envoi refusé : à refaire à la main
  }, function () { return "plus-tard"; });
}

var flushing = null;

function flush(user) {
  if (!user) { return Promise.resolve(); }
  if (flushing) { return flushing; }
  var sent = 0;
  flushing = outbox("readonly", function (store) { return store.getAll(); }).then(function (items) {
    var waiting = items.filter(function (item) { return item.state === "attente" && item.user === user; })
      .sort(function (a, b) { return a.savedAt - b.savedAt; });
    return waiting.reduce(function (chain, item) {
      return chain.then(function (stop) {
        if (stop) { return true; }
        return sendOne(item).then(function (outcome) {
          if (outcome === "envoye") {
            sent += 1;
            return outbox("readwrite", function (store) { return store.delete(item.key); }).then(function () { return false; });
          }
          if (outcome === "refuse") {
            item.state = "refuse";
            return outbox("readwrite", function (store) { return store.put(item); }).then(function () { return false; });
          }
          return true;  // pas de réseau, serveur indisponible ou session finie : on réessaiera
        });
      });
    }, Promise.resolve(false));
  }).catch(function () { return null; }).then(function () {
    flushing = null;
    return tellPages({ type: "envois", sent: sent });
  });
  return flushing;
}

self.addEventListener("message", function (event) {
  if (event.data && event.data.type === "envoyer") { event.waitUntil(flush(String(event.data.user || ""))); }
});
