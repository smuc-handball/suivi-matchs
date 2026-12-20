// Petits plus côté navigateur : équipe mémorisée, compte à rebours, relais du
// « prochain match », partage, copie du lien d'abonnement. Le site marche aussi sans JS.
(function () {
  var KEY = "smuc-equipe";
  var store = {
    get: function () { try { return localStorage.getItem(KEY); } catch (e) { return null; } },
    set: function (v) { try { localStorage.setItem(KEY, v); } catch (e) {} }
  };

  // 1. Accueil : on ouvre directement l'équipe déjà choisie, sauf si on revient pour en changer.
  var picks = document.querySelector(".picks");
  if (picks) {
    var saved = store.get();
    if (saved && location.search.indexOf("choisir") === -1 && document.querySelector('[data-pick="' + saved + '"]')) {
      location.replace(saved + "/");
      return;
    }
    if (saved) {
      var mine = picks.querySelector('[data-pick="' + saved + '"]');
      if (mine) mine.classList.add("is-mine");
    }
    picks.addEventListener("click", function (ev) {
      var a = ev.target.closest("[data-pick]");
      if (a) store.set(a.dataset.pick);
    });
  }

  var now = Date.now() / 1000;
  var GRACE = 2 * 3600; // un match reste « prochain » jusqu'à 2h après le coup d'envoi

  // 2. Si le prochain match est passé depuis la dernière mise à jour, on montre le suivant.
  var next = document.querySelector("section.next[data-ts]");
  if (next && +next.dataset.ts + GRACE < now) {
    var relays = document.querySelectorAll("template[data-next]");
    for (var i = 0; i < relays.length; i++) {
      var frag = relays[i].content.firstElementChild;
      if (frag && +frag.dataset.ts + GRACE >= now) { next.replaceWith(frag.cloneNode(true)); break; }
    }
  }
  document.querySelectorAll(".match[data-ts]").forEach(function (li) {
    if (li.dataset.ts && +li.dataset.ts + GRACE < now && li.querySelector(".score-tbd")) li.classList.add("is-past");
  });

  // 3. Compte à rebours lisible
  document.querySelectorAll("[data-countdown]").forEach(function (el) {
    var s = +el.dataset.countdown - now;
    if (s < -GRACE) return;
    var today = new Date(); today.setHours(0, 0, 0, 0);
    var day = new Date(+el.dataset.countdown * 1000); day.setHours(0, 0, 0, 0);
    var days = Math.round((day - today) / 864e5);
    el.textContent = s <= 0 ? "en cours" : days === 0 ? "aujourd'hui" : days === 1 ? "demain" : "dans " + days + " jours";
  });

  // 4. Une page équipe visitée devient l'équipe mémorisée
  var slug = document.body.dataset.team;
  if (slug) store.set(slug);

  // 5. Bannière « en direct » : on interroge Twitch uniquement pendant la fenêtre d'un match
  var live = document.querySelector(".live[data-twitch]");
  if (live) {
    var windows = [];
    try { windows = JSON.parse(live.dataset.windows); } catch (e) {}
    var inWindow = function () {
      var t = Date.now() / 1000;
      return windows.some(function (w) { return t >= w[0] && t <= w[1]; });
    };
    var check = function () {
      if (!inWindow()) { live.hidden = true; return; }
      fetch("https://decapi.me/twitch/uptime/" + encodeURIComponent(live.dataset.twitch), { cache: "no-store" })
        .then(function (r) { return r.ok ? r.text() : ""; })
        .then(function (txt) { live.hidden = !txt || /offline|error|not found/i.test(txt); })
        .catch(function () {});
    };
    if (inWindow()) { check(); setInterval(check, 120000); }
  }

  // 6. Partager le match (feuille de partage du téléphone, sinon WhatsApp)
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-share]");
    if (!b) return;
    var text = b.dataset.share;
    if (navigator.share) navigator.share({ text: text }).catch(function () {});
    else window.open("https://wa.me/?text=" + encodeURIComponent(text), "_blank", "noopener");
  });

  // 7. Copier le lien d'abonnement au calendrier
  document.querySelectorAll("[data-copy]").forEach(function (b) {
    b.addEventListener("click", function () {
      var label = b.textContent;
      (navigator.clipboard ? navigator.clipboard.writeText(b.dataset.copy) : Promise.reject())
        .then(function () { b.textContent = "Lien copié"; }, function () { prompt("Copie ce lien :", b.dataset.copy); })
        .finally(function () { setTimeout(function () { b.textContent = label; }, 2000); });
    });
  });
})();
