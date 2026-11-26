/* Campo de senha: cada caractere digitado vira "*" imediatamente.
   O botão de olho mostra a senha real. O valor real fica num <input type="hidden" name="senha">. */
(function () {
  var MASK = '*';

  function init(root) {
    var display = root.querySelector('[data-pw-display]');
    var real = root.querySelector('[data-pw-real]');
    var toggle = root.querySelector('[data-pw-toggle]');
    var chars = [];            // [{c: 'a'}]
    var shown = '';            // texto atualmente exibido no input
    var visible = false;

    function render() {
      var out = '';
      for (var i = 0; i < chars.length; i++) {
        out += visible ? chars[i].c : MASK;
      }
      var pos = display.selectionStart;
      display.value = out;
      shown = out;
      if (document.activeElement === display && pos !== null) {
        display.setSelectionRange(pos, pos);
      }
      real.value = chars.map(function (x) { return x.c; }).join('');
    }

    display.addEventListener('input', function () {
      var v = display.value, p = shown;
      var caret = display.selectionStart;
      if (caret === null) caret = v.length;
      var suffixLen = v.length - caret;
      var maxPrefix = Math.max(0, Math.min(caret, p.length - suffixLen));
      var prefixLen = 0;
      while (prefixLen < maxPrefix && p[prefixLen] === v[prefixLen]) prefixLen++;

      var inserted = v.slice(prefixLen, caret).split('').map(function (c) {
        return { c: c };
      });
      var head = chars.slice(0, prefixLen);
      var tail = chars.slice(p.length - suffixLen);
      chars = head.concat(inserted, tail);
      render();
    });

    if (toggle) {
      toggle.addEventListener('click', function () {
        visible = !visible;
        toggle.setAttribute('aria-pressed', visible ? 'true' : 'false');
        toggle.setAttribute('aria-label', visible ? 'Ocultar senha' : 'Mostrar senha');
        render();
        display.focus();
      });
    }
  }

  document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('[data-pw]').forEach(init);
  });
})();
