// Page selector: turns the unit/chapter eyebrow on each chapter page into a
// jump-to-page dropdown. The label stays as written; a transparent native
// <select> sits over it, so phones get the system picker and keyboards work.
// Template from the field-map skill: copy to the site root as nav.js and fill PAGES.
// Canonical live copy: technical-ai-safety-field-map/nav.js.
(function () {
  // Fill from the index cards: [group label, [[path from site root, option label], ...]].
  // The first group is the home page. Example from the TAS map:
  var PAGES = [["Field map", [["index.html", "Home · the map"]]], ["The eval loop", [["themes/error-analysis.html", "01 Error analysis"], ["themes/traces-tooling.html", "02 Traces & tooling"], ["themes/llm-judges.html", "03 LLM judges"], ["themes/synthetic-data.html", "04 Synthetic data"], ["themes/metrics-benchmarks.html", "05 Metrics & benchmarks"]]], ["What you are evaluating", [["themes/agents.html", "06 Agents"], ["themes/retrieval.html", "07 Retrieval & RAG"], ["themes/building.html", "08 Building systems"]]], ["How the work gets done", [["themes/dev-workflow.html", "09 Dev workflow"], ["themes/process-org.html", "10 Process & org"], ["themes/career-teaching.html", "11 Career & teaching"], ["themes/other.html", "12 Odds and ends"]]]];

  var root = new URL('.', document.currentScript.src);
  function init() {
    var box = document.querySelector('main .eyebrow .box');
    if (!box) return;
    var here = location.pathname.replace(/\/$/, '/index.html');
    var sel = document.createElement('select');
    sel.className = 'page-select';
    sel.setAttribute('aria-label', 'Jump to page');
    var current = null;
    PAGES.forEach(function (g) {
      var og = document.createElement('optgroup');
      og.label = g[0];
      g[1].forEach(function (p) {
        var o = new Option(p[1], new URL(p[0], root).href);
        if (new URL(p[0], root).pathname === here) { o.selected = true; current = o.value; }
        og.appendChild(o);
      });
      sel.appendChild(og);
    });
    if (!current) return; // page not in the list: leave the eyebrow alone
    sel.addEventListener('change', function () { if (sel.value !== current) location.href = sel.value; });
    // Back/forward restores the changed value from the bfcache; put it back.
    addEventListener('pageshow', function () { sel.value = current; });
    box.classList.add('page-pick');
    // Comments mode (annotate.js) comments on selected text, so there only the caret opens the
    // list and the label stays selectable. ponytail: read once at load; toggling comments
    // mid-page keeps the old hit area until reload.
    var annot = /[?&]annotate=(1|true|on)\b/.test(location.search);
    try { annot = annot || (localStorage.getItem('blogAnnotate') === '1' && !/[?&]annotate=(0|false|off)\b/.test(location.search)); } catch (e) {}
    if (annot) box.classList.add('page-pick-caret');
    box.appendChild(sel);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
