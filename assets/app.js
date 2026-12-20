// Petits plus côté navigateur : équipe mémorisée, compte à rebours, relais du
// « prochain match », partage, copie du lien d'abonnement. Le site marche aussi sans JS.
(function () {
  var KEY = "smuc-equipe";
  var store = {
    get: function () { try { return localStorage.getItem(KEY); } catch (e) { return null; } },
    set: function (v) { try { v ? localStorage.setItem(KEY, v) : localStorage.removeItem(KEY); } catch (e) {} }
  };

  // 1. Équipe favorite : choisie explicitement avec le cœur, retirée en le touchant à nouveau.
  var fav = store.get();
  var picks = document.querySelector(".picks");
  if (picks && fav && location.search.indexOf("choisir") === -1 && document.querySelector('[data-pick="' + fav + '"]')) {
    location.replace(fav + "/");
    return;
  }
  function paintFav() {
    document.querySelectorAll("[data-fav]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.dataset.fav === fav));
    });
  }
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-fav]");
    if (!b) return;
    ev.preventDefault();
    fav = fav === b.dataset.fav ? null : b.dataset.fav;
    store.set(fav);
    paintFav();
  });
  paintFav();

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

  // 2b. Dernier match mis en avant pendant 2 jours et demi après le coup d'envoi
  var last = document.querySelector("section.last[data-ts]");
  if (last && now - +last.dataset.ts < 60 * 3600 && now > +last.dataset.ts) last.hidden = false;

  // 3. Compte à rebours lisible
  document.querySelectorAll("[data-countdown]").forEach(function (el) {
    var s = +el.dataset.countdown - now;
    if (s < -GRACE) return;
    var today = new Date(); today.setHours(0, 0, 0, 0);
    var day = new Date(+el.dataset.countdown * 1000); day.setHours(0, 0, 0, 0);
    var days = Math.round((day - today) / 864e5);
    el.textContent = s <= 0 ? "en cours" : days === 0 ? "aujourd'hui" : days === 1 ? "demain" : "dans " + days + " jours";
  });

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

  // 6b. Partager le score en image (dessinée dans le navigateur)
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-share-score]");
    if (!b) return;
    var d = JSON.parse(b.dataset.shareScore);
    var logo = new Image();
    logo.onload = logo.onerror = function () {
      var c = document.createElement("canvas"); c.width = 1080; c.height = 1080;
      var x = c.getContext("2d");
      x.fillStyle = "#000"; x.fillRect(0, 0, 1080, 1080);
      for (var i = 410; i < 670; i += 18) { x.fillStyle = "#2a2a28"; x.fillRect(i, 0, 6, 1080); }
      if (logo.naturalWidth) { x.fillStyle = "#fff"; x.fillRect(440, 70, 200, 200); x.drawImage(logo, 450, 80, 180, 180); }
      x.fillStyle = "#fff"; x.textAlign = "center";
      x.font = "400 52px Graduate, serif"; x.fillText(d.team, 540, 360);
      x.font = "600 40px Barlow, sans-serif"; x.fillStyle = "#cfcfca"; x.fillText(d.date, 540, 425);
      x.fillStyle = "#fff"; x.font = "800 260px 'Barlow Condensed', sans-serif";
      x.fillText(d.home ? d.us + "–" + d.them : d.them + "–" + d.us, 540, 700);
      x.font = "700 56px 'Barlow Condensed', sans-serif";
      x.fillText((d.home ? "contre " : "chez ") + d.opp, 540, 800);
      x.font = "600 40px Barlow, sans-serif"; x.fillStyle = "#cfcfca";
      x.fillText(d.verdict + (d.ht ? ", mi-temps " + d.ht : ""), 540, 870);
      x.font = "500 30px Barlow, sans-serif"; x.fillText(d.url.replace("https://", ""), 540, 1010);
      c.toBlob(function (blob) {
        var file = new File([blob], "smuc-score.png", { type: "image/png" });
        var sc = d.home ? d.us + "-" + d.them : d.them + "-" + d.us;
        var text = d.team + (d.home ? " contre " : " chez ") + d.opp + " : " + sc + "\n" + d.url;
        if (navigator.canShare && navigator.canShare({ files: [file] })) {
          navigator.share({ files: [file], text: text }).catch(function () {});
        } else {
          var a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "smuc-score.png"; a.click();
        }
      }, "image/png");
    };
    logo.src = new URL("../logo.jpg", location.href).href;
  });

  // 7. Copier le lien d'abonnement au calendrier
  document.querySelectorAll("[data-copy]").forEach(function (b) {
    b.addEventListener("click", function () {
      var span = b.querySelector("span") || b, label = span.textContent;
      (navigator.clipboard ? navigator.clipboard.writeText(b.dataset.copy) : Promise.reject())
        .then(function () { span.textContent = "Lien copié"; }, function () { prompt("Copie ce lien :", b.dataset.copy); })
        .finally(function () { setTimeout(function () { span.textContent = label; }, 2000); });
    });
  });
})();
