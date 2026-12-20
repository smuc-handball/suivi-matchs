// Petits plus côté navigateur : compte à rebours, relais du « prochain match »,
// équipe favorite, copie du lien d'abonnement. Le site marche aussi sans JS.
(function () {
  var now = Date.now() / 1000;
  var GRACE = 2 * 3600; // un match reste « prochain » jusqu'à 2h après le coup d'envoi

  // 1. Si le prochain match est passé depuis la dernière mise à jour, on montre le suivant.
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

  // 2. Compte à rebours lisible
  document.querySelectorAll("[data-countdown]").forEach(function (el) {
    var s = +el.dataset.countdown - now;
    if (s < -GRACE) return;
    var start = new Date(+el.dataset.countdown * 1000);
    var today = new Date(); today.setHours(0, 0, 0, 0);
    var day = new Date(start); day.setHours(0, 0, 0, 0);
    var days = Math.round((day - today) / 864e5);
    var txt;
    if (s <= 0) txt = "en cours";
    else if (days === 0) txt = "aujourd'hui";
    else if (days === 1) txt = "demain";
    else txt = "dans " + days + " jours";
    el.textContent = txt;
  });

  // 3. Équipe favorite (mémorisée sur ce téléphone)
  var KEY = "smuc-fav";
  var fav = null;
  try { fav = localStorage.getItem(KEY); } catch (e) {}
  function paint() {
    document.querySelectorAll("[data-fav]").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.fav === fav)); });
    document.querySelectorAll(".tabs a, .h-card").forEach(function (el) { el.classList.toggle("is-fav", el.dataset.slug === fav); });
  }
  document.querySelectorAll("[data-fav]").forEach(function (b) {
    b.addEventListener("click", function () {
      fav = fav === b.dataset.fav ? null : b.dataset.fav;
      try { fav ? localStorage.setItem(KEY, fav) : localStorage.removeItem(KEY); } catch (e) {}
      paint();
    });
  });
  paint();

  // 4. Onglet courant visible dans la barre
  var cur = document.querySelector('.tabs a[aria-current="page"]');
  if (cur) cur.scrollIntoView({ block: "nearest", inline: "center" });

  // 5. Copier le lien d'abonnement
  document.querySelectorAll("[data-copy]").forEach(function (b) {
    b.addEventListener("click", function () {
      var label = b.textContent;
      (navigator.clipboard ? navigator.clipboard.writeText(b.dataset.copy) : Promise.reject())
        .then(function () { b.textContent = "Lien copié"; }, function () { prompt("Copie ce lien :", b.dataset.copy); })
        .finally(function () { setTimeout(function () { b.textContent = label; }, 2000); });
    });
  });
})();
