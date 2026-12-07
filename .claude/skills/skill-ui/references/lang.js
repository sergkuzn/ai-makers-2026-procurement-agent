/* ============================================================
   skill-ui - German / English swap for a page with no framework
   ============================================================
   Every user-facing string exists in both languages. On a static
   page, carry the pair on the element and swap it here.

     <script src="references/lang.js" defer></script>

   ONE RULE DECIDES WHETHER THIS WORKS:

     data-de / data-en go only on an element with NO element
     children. The swap sets textContent, which replaces
     everything inside - put it on the <h1> of the hero pattern
     and the <em class="grad"> inside it is gone on the first
     click. Wrap each run of text in its own <span>.

   Attributes that are also text get their own suffix:
     data-de-ph  placeholder     data-de-at  alt
     data-de-al  aria-label      data-de-ti  title
     data-de-ct  content (for <meta name="description">)

   Write the German into the element as well as into data-de, so
   the page is correct before this file runs and for anyone with
   JavaScript off.
   ============================================================ */

(function () {
  var ATTRS = { ph: "placeholder", al: "aria-label", at: "alt", ti: "title", ct: "content" };

  function setLang(l) {
    document.documentElement.lang = l;

    document.querySelectorAll("[data-de]").forEach(function (el) {
      el.textContent = el.dataset[l];
    });

    Object.keys(ATTRS).forEach(function (k) {
      var key = l + k[0].toUpperCase() + k.slice(1);          // "de" + "Ph"
      document.querySelectorAll("[data-de-" + k + "]").forEach(function (el) {
        el.setAttribute(ATTRS[k], el.dataset[key]);
      });
    });

    document.querySelectorAll(".lang [data-lang]").forEach(function (a) {
      a.classList.toggle("on", a.dataset.lang === l);
    });
  }

  // The switch is <a href="#">, so the click has to be stopped or the
  // page jumps to the top every time someone changes language.
  document.addEventListener("click", function (e) {
    var a = e.target.closest(".lang [data-lang]");
    if (!a) return;
    e.preventDefault();
    setLang(a.dataset.lang);
  });

  window.setLang = setLang;
})();
