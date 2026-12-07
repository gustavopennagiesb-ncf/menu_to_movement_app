/* Menu to Movement: numbers count up to their value when they appear or change.
   Decoration only: the text always ends on exactly what the server sent, and nothing runs for
   people who ask for reduced motion. Dash loads every .js file in assets/ by itself. */
(function () {
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  var SELECTOR = ".m2m-big-number, .m2m-card-number, .m2m-meal-big";
  var WHOLE = /^\d{1,3}(,\d{3})*$|^\d+$/;  // only plain whole numbers like 62 or 1,080 move
  var DURATION = 900;

  function format(n) { return Math.round(n).toLocaleString("en-US"); }
  function ease(t) { return 1 - Math.pow(1 - t, 3); }

  function animate(el) {
    var text = (el.textContent || "").trim();
    if (text === el._m2mShown) return;                 // a frame we wrote ourselves
    if (!WHOLE.test(text)) { el._m2mLast = undefined; return; }
    var target = parseInt(text.replace(/,/g, ""), 10);
    var from = typeof el._m2mLast === "number" ? el._m2mLast : 0;
    el._m2mLast = target;
    if (from === target) return;
    var start = null, token = {};
    el._m2mToken = token;
    function step(now) {
      if (el._m2mToken !== token) return;              // a newer value took over
      if (start === null) start = now;
      var t = Math.min(1, (now - start) / DURATION);
      el._m2mShown = t < 1 ? format(from + (target - from) * ease(t)) : text;
      el.textContent = el._m2mShown;
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  function scan(root) {
    if (!root || root.nodeType !== 1) return;
    if (root.matches && root.matches(SELECTOR)) animate(root);
    if (root.querySelectorAll) root.querySelectorAll(SELECTOR).forEach(animate);
  }

  new MutationObserver(function (records) {
    records.forEach(function (r) {
      if (r.type === "characterData") { scan(r.target.parentElement); return; }
      if (r.target.matches && r.target.matches(SELECTOR)) { animate(r.target); return; }
      r.addedNodes.forEach(scan);
    });
  }).observe(document.documentElement, { childList: true, subtree: true, characterData: true });
})();
