/* Plans d'engagement ConvergeFood : petit script local, sans bibliothèque.
   La page reste utilisable sans JavaScript (bouton « Filtrer », formulaires classiques). */
(function () {
  "use strict";
  document.documentElement.classList.add("js");

  /* Une page anglaise donne la traduction des textes (bloc JSON « textes »). */
  var texts = document.getElementById("textes");
  texts = texts ? JSON.parse(texts.textContent) : {};
  function t(text) { return texts[text] || text; }

  function onReady(fn) {
    if (document.readyState !== "loading") { fn(); } else { document.addEventListener("DOMContentLoaded", fn); }
  }

  /* Filtres : envoi automatique au changement, paramètres vides retirés de l'adresse. */
  function setupFilters() {
    document.querySelectorAll("form[data-autosubmit]").forEach(function (form) {
      form.addEventListener("change", function (event) {
        if (event.target.matches("select, input[type=date]")) {
          if (typeof form.requestSubmit === "function") { form.requestSubmit(); } else { form.submit(); }
        }
      });
    });
    document.querySelectorAll("form[data-clean-get]").forEach(function (form) {
      form.addEventListener("submit", function () {
        form.querySelectorAll("select, input").forEach(function (field) {
          if (field.name && field.value === "" && field.type !== "submit") { field.disabled = true; }
        });
        window.setTimeout(function () {
          form.querySelectorAll("[disabled]").forEach(function (field) { field.disabled = false; });
        }, 0);
      });
    });
    /* Sur téléphone, les filtres restent repliés sous leur bouton ; sur ordinateur, toujours ouverts. */
    var phone = window.matchMedia ? window.matchMedia("(max-width: 767px)") : null;
    var boxes = document.querySelectorAll("details[data-fold-on-phone]");
    function fold() {
      boxes.forEach(function (box) { box.open = !(phone && phone.matches); });
    }
    if (boxes.length) {
      fold();
      if (phone && phone.addEventListener) { phone.addEventListener("change", fold); }
    }
  }

  /* Listes qui dépendent d'une autre liste (coopérative → engagement, entrée/sortie → motif). */
  function setupDependentSelects() {
    document.querySelectorAll("select[data-depends-on]").forEach(function (select) {
      var parentName = select.getAttribute("data-depends-on");
      var parents = document.querySelectorAll('[name="' + parentName + '"]');
      if (!parents.length) { return; }
      var all = Array.prototype.map.call(select.options, function (option) { return option.cloneNode(true); });
      function parentValue() {
        var value = "";
        parents.forEach(function (field) {
          if (field.type === "radio") { if (field.checked) { value = field.value; } } else { value = field.value; }
        });
        return value;
      }
      function refresh() {
        var current = select.value;
        var wanted = parentValue();
        select.replaceChildren();
        all.forEach(function (option) {
          var group = option.getAttribute("data-parent");
          if (!option.value || !group || group === wanted) { select.appendChild(option.cloneNode(true)); }
        });
        select.value = current;
        if (select.value !== current) { select.value = ""; }
        select.dispatchEvent(new Event("change", { bubbles: false }));
      }
      parents.forEach(function (field) { field.addEventListener("change", refresh); });
      refresh();
    });
  }

  /* Formulaire Kobo simulé : la valeur atteinte n'apparaît que si l'engagement a une cible. */
  function setupTargetField() {
    var select = document.querySelector("select[data-target-field]");
    if (!select) { return; }
    var box = document.getElementById(select.getAttribute("data-target-field"));
    if (!box) { return; }
    var hint = box.querySelector("[data-target-hint]");
    function refresh() {
      var option = select.options[select.selectedIndex];
      var target = option ? option.getAttribute("data-target") : "";
      box.hidden = !target;
      if (hint) { hint.textContent = target ? t("Cible : ") + target : ""; }
    }
    select.addEventListener("change", refresh);
    refresh();
  }

  /* Bandeau « Hors ligne : données du … » quand le navigateur n'a plus de réseau,
     ou quand la page vient des pages gardées par l'application (data-kept, posé par sw.js). */
  function setupOffline() {
    var banners = document.querySelectorAll("[data-offline]");
    function refresh() {
      banners.forEach(function (banner) {
        banner.hidden = navigator.onLine !== false && !banner.hasAttribute("data-kept");
      });
    }
    window.addEventListener("online", refresh);
    window.addEventListener("offline", refresh);
    refresh();
  }

  /* « Plus tard » : la barre d'installation ne revient qu'après ce nombre de jours. */
  var INSTALL_LATER_KEY = "cf-installer-plus-tard";
  var INSTALL_LATER_DAYS = 7;
  var DAY_MS = 86400000;

  function installPostponed() {
    try {
      var at = Number(window.localStorage.getItem(INSTALL_LATER_KEY));
      return at > 0 && Date.now() - at < INSTALL_LATER_DAYS * DAY_MS;
    } catch (error) {
      return false;
    }
  }

  function alreadyInstalled() {
    return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  }

  /* Application installable : service worker, boutons « Installer l'application », et barre proposée au
     lancement sur téléphone. Sur Android, Chrome fabrique alors une vraie application à partir du site.
     Un iPhone n'a pas de bouton d'installation : la barre lui dit les deux gestes à faire. */
  function setupPwa() {
    if ("serviceWorker" in navigator && window.isSecureContext) {
      window.addEventListener("load", function () {
        navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(function () { return null; });
      });
      setupSilentUpdates();
    }
    var deferred = null;
    var buttons = document.querySelectorAll("[data-install]");
    var bar = document.querySelector("[data-install-bar]");
    function showBar() {
      if (bar && !alreadyInstalled() && !installPostponed()) { bar.hidden = false; }
    }
    function hideBar() {
      if (bar) { bar.hidden = true; }
    }
    window.addEventListener("beforeinstallprompt", function (event) {
      event.preventDefault();
      deferred = event;
      buttons.forEach(function (button) { button.hidden = false; });
      showBar();
    });
    buttons.forEach(function (button) {
      button.addEventListener("click", function () {
        if (!deferred) { return; }
        deferred.prompt();
        deferred.userChoice.then(function () {
          deferred = null;
          buttons.forEach(function (b) { b.hidden = true; });
          hideBar();
        });
      });
    });
    window.addEventListener("appinstalled", function () {
      buttons.forEach(function (b) { b.hidden = true; });
      hideBar();
    });
    if (bar) {
      var later = bar.querySelector("[data-install-later]");
      if (later) {
        later.addEventListener("click", function () {
          try {
            window.localStorage.setItem(INSTALL_LATER_KEY, String(Date.now()));
          } catch (error) { /* navigation privée : la barre reviendra à la prochaine page */ }
          hideBar();
        });
      }
      var how = bar.querySelector("[data-install-how]");
      if (how && /iphone|ipad|ipod/i.test(window.navigator.userAgent)) {
        how.textContent = how.getAttribute("data-iphone");
        how.hidden = false;
        showBar();
      }
    }
  }

  /* Dès que le réseau revient, et quand l'application revient à l'écran (au plus toutes les 30 minutes),
     le téléphone cherche une nouvelle version. Elle s'installe seule ; la page ouverte n'est pas rechargée. */
  function setupSilentUpdates() {
    var lastCheck = Date.now();
    function check() {
      if (!navigator.onLine) { return; }
      lastCheck = Date.now();
      navigator.serviceWorker.getRegistration("/").then(function (registration) {
        return registration ? registration.update() : null;
      }).catch(function () { return null; });
    }
    window.addEventListener("online", check);
    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState === "visible" && Date.now() - lastCheck > 30 * 60 * 1000) { check(); }
    });
  }

  /* Les pages gardées pour le hors-ligne sont effacées après une déconnexion (page de connexion) et quand la
     langue change : elles ne reviennent pas dans l'autre langue. */
  function clearOfflinePages() {
    var lang = document.documentElement.lang, before = lang;
    try {
      before = window.localStorage.getItem("convergefood-langue") || lang;
      if (document.body.hasAttribute("data-bilingual")) {  /* page hors ligne : les deux langues, on montre la sienne */
        document.querySelectorAll("[data-lang]").forEach(function (b) { b.hidden = b.getAttribute("data-lang") !== before; });
        return;
      }
      window.localStorage.setItem("convergefood-langue", lang);
    } catch (error) { before = lang; }
    if ((before === lang && !document.body.hasAttribute("data-clear-offline")) || !("caches" in window)) { return; }
    caches.keys().then(function (names) {
      names.forEach(function (name) {
        if (name.indexOf("convergefood-pages") === 0) { caches.delete(name); }
      });
    }).catch(function () { return null; });
  }

  /* Petits boutons : copier un lien, imprimer, confirmer une action. */
  function setupButtons() {
    document.querySelectorAll("[data-copy]").forEach(function (button) {
      button.addEventListener("click", function () {
        var source = document.querySelector(button.getAttribute("data-copy"));
        var text = source ? (source.value || source.textContent || "").trim() : "";
        var label = button.querySelector("[data-label]") || button;
        var initial = label.textContent;
        function done() {
          label.textContent = t("Lien copié");
          window.setTimeout(function () { label.textContent = initial; }, 2500);
        }
        if (navigator.clipboard && window.isSecureContext) {
          navigator.clipboard.writeText(text).then(done, function () { window.prompt(t("Copiez le lien :"), text); });
        } else {
          window.prompt(t("Copiez le lien :"), text);
        }
      });
    });
    document.querySelectorAll("[data-print]").forEach(function (button) {
      button.hidden = false;
      button.addEventListener("click", printWhenImagesReady);
    });
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        if (!window.confirm(form.getAttribute("data-confirm"))) { event.preventDefault(); }
      });
    });
  }

  /* Menus déroulants (details) : fermés par Échap ou par un clic ailleurs. */
  function setupMenus() {
    var menus = document.querySelectorAll("details.usermenu, details.phone-menu, details.head-menu");
    document.addEventListener("click", function (event) {
      menus.forEach(function (menu) {
        if (menu.open && !menu.contains(event.target)) { menu.open = false; }
      });
    });
    document.addEventListener("keydown", function (event) {
      if (event.key !== "Escape") { return; }
      menus.forEach(function (menu) {
        if (menu.open) { menu.open = false; menu.querySelector("summary").focus(); }
      });
    });
  }

  /* Choix de fichier : le nom du fichier choisi remplace « Aucun fichier choisi ». */
  function printWhenImagesReady() {
    // Les images en chargement différé (loading="lazy") hors de l'écran ne s'impriment pas : on les charge d'abord.
    var images = Array.prototype.slice.call(document.querySelectorAll('img[loading="lazy"]'));
    images.forEach(function (image) { image.loading = "eager"; });
    Promise.all(images.map(function (image) {
      if (image.complete) { return Promise.resolve(); }
      return new Promise(function (done) {
        image.addEventListener("load", done, { once: true });
        image.addEventListener("error", done, { once: true });
      });
    })).then(function () { window.print(); });
  }

  function setupFilePicks() {
    document.querySelectorAll(".file-pick input[type='file']").forEach(function (input) {
      var name = input.parentNode.querySelector(".file-name");
      if (!name) { return; }
      input.addEventListener("change", function () {
        name.textContent = input.files && input.files.length ? input.files[0].name : name.getAttribute("data-empty");
      });
    });
  }


  /* Un envoi n'est enregistré qu'une fois (voir core/once.py). Chaque affichage d'un formulaire reçoit un
     numéro d'envoi neuf, même une page reprise du cache ou de l'historique ; un double appui n'envoie qu'une fois. */
  function newKey() {
    if (window.crypto && window.crypto.randomUUID) { return window.crypto.randomUUID(); }
    var bytes = new Uint8Array(16);
    window.crypto.getRandomValues(bytes);
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    var hex = Array.prototype.map.call(bytes, function (b) { return (b + 256).toString(16).slice(1); }).join("");
    return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
  }

  function releaseForm(form) {
    form.removeAttribute("data-sending");
    form.querySelectorAll("[type='submit']").forEach(function (button) {
      button.disabled = false;
      button.removeAttribute("aria-busy");
    });
  }

  function freshKeys() {
    if (!window.crypto || !window.crypto.getRandomValues) { return; }
    document.querySelectorAll("input[name='envoi']").forEach(function (input) { input.value = newKey(); });
    document.querySelectorAll("form[data-sending]").forEach(releaseForm);
  }

  var RELEASE_AFTER_MS = 20000;  // sans réponse au bout de 20 s, on peut renvoyer : le numéro évite le doublon

  function setupSubmitOnce() {
    freshKeys();
    window.addEventListener("pageshow", function (event) { if (event.persisted) { freshKeys(); } });
    document.querySelectorAll("form[method='post']").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        if (event.defaultPrevented) { return; }
        if (form.hasAttribute("data-sending")) { event.preventDefault(); return; }
        if (form.hasAttribute("data-reducing")) {  // la photo est encore en cours de réduction : on l'attend
          event.preventDefault();
          var submitter = event.submitter;
          var wait = window.setInterval(function () {
            if (form.hasAttribute("data-reducing")) { return; }
            window.clearInterval(wait);
            if (!form.requestSubmit) { form.submit(); } else if (submitter) { form.requestSubmit(submitter); } else { form.requestSubmit(); }
          }, 150);
          return;
        }
        form.setAttribute("data-sending", "");
        // Les boutons sont désactivés juste après l'envoi : désactivés avant, leur valeur ne partirait pas.
        window.setTimeout(function () {
          form.querySelectorAll("[type='submit']").forEach(function (button) {
            button.disabled = true;
            button.setAttribute("aria-busy", "true");
          });
        }, 0);
        window.setTimeout(function () { releaseForm(form); }, RELEASE_AFTER_MS);
      });
    });
  }

  /* Une photo est réduite sur le téléphone avant l'envoi (data-photo-max pixels au plus, en JPEG) : quelques
     centaines de Ko au lieu de plusieurs Mo sur un réseau 3G. Si le navigateur ne sait pas le faire, la photo part
     telle quelle ; le serveur la réduit de toute façon. */
  var PHOTO_TYPES = /^image\/(jpeg|png|webp)$/;

  function sizeText(bytes) {
    if (bytes < 1024 * 1024) { return Math.max(1, Math.round(bytes / 1024)) + t("\u00a0Ko"); }
    return (bytes / 1024 / 1024).toFixed(1).replace(".", t(",")) + t("\u00a0Mo");
  }

  function reducePhoto(file, maxSide) {
    return new Promise(function (resolve) {
      if (!PHOTO_TYPES.test(file.type) || !window.URL || !window.File) { resolve(file); return; }
      var url = URL.createObjectURL(file);
      var image = new Image();
      image.onerror = function () { URL.revokeObjectURL(url); resolve(file); };
      image.onload = function () {
        var scale = Math.min(1, maxSide / Math.max(image.naturalWidth, image.naturalHeight));
        var canvas = document.createElement("canvas");
        canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
        canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
        var context = canvas.getContext("2d");
        context.fillStyle = "#fff";  // le fond transparent d'un PNG devient blanc, comme sur le serveur
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);
        if (!canvas.toBlob) { resolve(file); return; }
        canvas.toBlob(function (blob) {
          if (!blob || blob.size >= file.size) { resolve(file); return; }
          var name = file.name.replace(/\.[^.]*$/, "") + ".jpg";
          resolve(new File([blob], name, { type: "image/jpeg", lastModified: Date.now() }));
        }, "image/jpeg", 0.82);
      };
      image.src = url;
    });
  }

  function setupPhotoReduce() {
    if (typeof DataTransfer !== "function") { return; }
    document.querySelectorAll("input[type='file'][data-photo-max]").forEach(function (input) {
      input.addEventListener("change", function () {
        var file = input.files && input.files[0];
        if (!file) { return; }
        var form = input.form;
        if (form) { form.setAttribute("data-reducing", ""); }
        // Au pire, l'envoi attend la réduction 15 secondes, puis la photo part telle quelle.
        var giveUp = window.setTimeout(function () { if (form) { form.removeAttribute("data-reducing"); } }, 15000);
        reducePhoto(file, parseInt(input.getAttribute("data-photo-max"), 10) || 1280).then(function (smaller) {
          window.clearTimeout(giveUp);
          if (form) { form.removeAttribute("data-reducing"); }
          if (smaller === file) { return; }
          try {
            var transfer = new DataTransfer();
            transfer.items.add(smaller);
            input.files = transfer.files;
          } catch (error) {
            return;  // le navigateur garde la photo d'origine
          }
          var label = input.parentNode.querySelector(".file-name");
          if (label) { label.textContent = file.name + t("\u00a0: photo réduite à %s pour l'envoi").replace("%s", sizeText(smaller.size)); }
        });
      });
    });
  }

  /* Envois gardés sur le téléphone faute de réseau (static/js/sw.js). Le bandeau dit combien attendent ;
     ils partent dès qu'une page s'ouvre ou que le réseau revient, seulement pour le compte qui les a remplis. */
  var OUTBOX_DB = "convergefood-envois";
  var OUTBOX_STORE = "envois";

  function outboxDo(mode, action) {
    return new Promise(function (resolve) {
      if (!window.indexedDB) { resolve([]); return; }
      var opening = indexedDB.open(OUTBOX_DB, 1);
      opening.onupgradeneeded = function () { opening.result.createObjectStore(OUTBOX_STORE, { keyPath: "key" }); };
      opening.onerror = function () { resolve([]); };
      opening.onsuccess = function () {
        var db = opening.result;
        var transaction = db.transaction(OUTBOX_STORE, mode);
        var asked = action(transaction.objectStore(OUTBOX_STORE));
        transaction.oncomplete = function () { db.close(); resolve(asked && asked.result ? asked.result : []); };
        transaction.onerror = function () { db.close(); resolve([]); };
      };
    });
  }

  function plural(count, one, many) { return count === 1 ? one : count + " " + many; }

  function setupOutbox() {
    var banner = document.querySelector("[data-outbox]");
    if (!banner || !("serviceWorker" in navigator) || !window.isSecureContext) { return; }
    var account = banner.getAttribute("data-account") || "";
    var text = banner.querySelector("[data-outbox-text]");
    var clear = banner.querySelector("[data-outbox-clear]");

    function mine(items) { return items.filter(function (item) { return item.user === account; }); }

    function show(sent) {
      outboxDo("readonly", function (store) { return store.getAll(); }).then(function (items) {
        var own = mine(items);
        var waiting = own.filter(function (item) { return item.state === "attente"; }).length;
        var refused = own.filter(function (item) { return item.state === "refuse"; }).length;
        var parts = [];
        if (sent && !waiting) {
          parts.push(plural(sent, t("L'envoi gardé est parti\u00a0: il est enregistré."), t("envois gardés sont partis\u00a0: ils sont enregistrés.")));
        }
        if (waiting) {
          parts.push(plural(waiting, t("1 envoi attend le réseau\u00a0: il partira tout seul."), t("envois attendent le réseau\u00a0: ils partiront tout seuls.")));
        }
        if (refused) {
          parts.push(plural(refused, t("1 envoi gardé n'a pas été accepté\u00a0: refaites-le."), t("envois gardés n'ont pas été acceptés\u00a0: refaites-les.")));
        }
        text.textContent = parts.join(" ");
        clear.hidden = !refused;
        banner.hidden = !parts.length;
      });
    }

    function send() {
      if (navigator.onLine === false) { return; }
      navigator.serviceWorker.ready.then(function (registration) {
        if (registration.active) { registration.active.postMessage({ type: "envoyer", user: account }); }
      });
    }

    navigator.serviceWorker.addEventListener("message", function (event) {
      if (event.data && event.data.type === "envois") { show(event.data.sent || 0); }
    });
    clear.addEventListener("click", function () {
      outboxDo("readwrite", function (store) {
        var reading = store.getAll();
        reading.onsuccess = function () {
          mine(reading.result || []).forEach(function (item) { if (item.state === "refuse") { store.delete(item.key); } });
        };
        return null;
      }).then(function () { show(0); });
    });
    window.addEventListener("online", send);
    show(0);
    send();
  }

  /* Bouton « Revenir » d'une page sans adresse de retour connue (page « Envoi gardé »). */
  function setupBackButtons() {
    document.querySelectorAll("[data-back]").forEach(function (button) {
      button.addEventListener("click", function () { window.history.back(); });
    });
  }

  // Case « Afficher le mot de passe » sous les champs de mot de passe : on tape plus sûrement sur un petit clavier.
  // Le champ redevient masqué à l'envoi, pour que le navigateur propose de retenir le mot de passe.
  function setupShowPassword() {
    document.querySelectorAll("form").forEach(function (form) {
      var fields = form.querySelectorAll("input[type='password']");
      if (!fields.length || form.querySelector(".show-pass")) { return; }
      var last = fields[fields.length - 1];
      var holder = last.closest(".field") || last;
      var label = document.createElement("label");
      var box = document.createElement("input");
      label.className = "show-pass";
      box.type = "checkbox";
      label.appendChild(box);
      label.appendChild(document.createTextNode(fields.length > 1 ? t("Afficher les mots de passe") : t("Afficher le mot de passe")));
      holder.insertAdjacentElement("afterend", label);
      function show(visible) {
        fields.forEach(function (field) { field.type = visible ? "text" : "password"; });
      }
      box.addEventListener("change", function () { show(box.checked); });
      form.addEventListener("submit", function () { box.checked = false; show(false); });
    });
  }

  /* Bouton « Écouter » : le téléphone lit à voix haute le titre et le texte du message ou du conseil, sans rien
     télécharger. Un second appui arrête la lecture. Le bouton reste caché si le navigateur ne sait pas lire. */
  function setupListen() {
    var buttons = document.querySelectorAll("[data-listen]");
    var synth = window.speechSynthesis;
    if (!buttons.length || !synth || typeof window.SpeechSynthesisUtterance !== "function") { return; }
    var speaking = null;
    function frenchVoice() {
      var voices = synth.getVoices() || [];
      for (var i = 0; i < voices.length; i += 1) {
        if (/^fr([-_]|$)/i.test(voices[i].lang)) { return voices[i]; }
      }
      return null;
    }
    function stop() {
      if (!speaking) { return; }
      speaking.classList.remove("is-speaking");
      speaking.setAttribute("aria-pressed", "false");
      speaking.querySelector("span").textContent = t("Écouter");
      speaking = null;
    }
    buttons.forEach(function (button) {
      button.hidden = false;
      button.setAttribute("aria-pressed", "false");
      button.addEventListener("click", function () {
        var same = speaking === button;
        synth.cancel();
        stop();
        if (same) { return; }
        var scope = button.closest("[data-listen-scope]");
        var parts = scope ? scope.querySelectorAll("[data-listen-text]") : [];
        var text = Array.prototype.map.call(parts, function (part) { return part.textContent.trim(); }).join(". ");
        if (!text) { return; }
        var utterance = new window.SpeechSynthesisUtterance(text);
        var voice = frenchVoice();
        utterance.lang = voice ? voice.lang : "fr-FR";
        if (voice) { utterance.voice = voice; }
        utterance.rate = 0.95;
        utterance.onend = function () { if (speaking === button) { stop(); } };
        utterance.onerror = utterance.onend;
        speaking = button;
        button.classList.add("is-speaking");
        button.setAttribute("aria-pressed", "true");
        button.querySelector("span").textContent = t("Arrêter");
        synth.speak(utterance);
      });
    });
    // Un son ou une vidéo qui démarre arrête la lecture à voix haute.
    document.addEventListener("play", function () { synth.cancel(); stop(); }, true);
    window.addEventListener("pagehide", function () { synth.cancel(); });
  }

  /* Un seul son ou une seule vidéo à la fois : celui qui démarre met les autres en pause. */
  function setupMedia() {
    document.addEventListener("play", function (event) {
      document.querySelectorAll("audio, video").forEach(function (media) {
        if (media !== event.target && !media.paused) { media.pause(); }
      });
    }, true);
  }

  onReady(function () {
    setupFilePicks();
    setupFilters();
    setupDependentSelects();
    setupTargetField();
    setupOffline();
    setupPwa();
    clearOfflinePages();
    setupButtons();
    setupMenus();
    setupShowPassword();
    setupPhotoReduce();
    setupOutbox();
    setupBackButtons();
    setupListen();
    setupMedia();
    setupSubmitOnce();  // en dernier : ses écouteurs passent après ceux qui peuvent annuler un envoi
  });
})();
