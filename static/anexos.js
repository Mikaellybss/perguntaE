/* Pré-visualização e validação dos anexos antes do envio. */
(function () {
  var MAX_ARQUIVOS = 5, MAX_BYTES = 10 * 1024 * 1024;
  var EXT = ['png', 'jpg', 'jpeg', 'gif', 'webp', 'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt', 'zip'];

  document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('input[data-anexos]').forEach(function (input) {
      var campo = input.closest('.anexo-campo');
      var lista = campo.querySelector('[data-anexos-lista]');
      var erro = campo.querySelector('[data-anexos-erro]');

      input.addEventListener('change', function () {
        var arquivos = Array.prototype.slice.call(input.files);
        var msg = '';
        if (arquivos.length > MAX_ARQUIVOS) {
          msg = 'Envie no máximo ' + MAX_ARQUIVOS + ' arquivos por vez.';
        }
        arquivos.forEach(function (f) {
          var ext = f.name.indexOf('.') > -1 ? f.name.split('.').pop().toLowerCase() : '';
          if (!msg && EXT.indexOf(ext) === -1) msg = 'Tipo de arquivo não permitido: ' + f.name;
          if (!msg && f.size > MAX_BYTES) msg = 'O arquivo ' + f.name + ' passa de 10 MB.';
        });

        lista.innerHTML = '';
        if (msg) {
          input.value = '';
          erro.textContent = msg;
          erro.style.display = 'block';
          return;
        }
        erro.style.display = 'none';
        arquivos.forEach(function (f) {
          var li = document.createElement('li');
          li.textContent = f.name;
          lista.appendChild(li);
        });
      });
    });
  });
})();
