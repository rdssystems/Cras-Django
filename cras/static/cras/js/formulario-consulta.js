(function () {
    'use strict';
    var secao = document.getElementById('consulta-cadunico');
    if (!secao) return;
    var visita = document.getElementById('consulta-visita');
    var campoVisita = document.getElementById('consulta-campo-3');
    function atualizarVisita() {
        campoVisita.hidden = !visita.checked;
    }
    visita.addEventListener('change', atualizarVisita);
    atualizarVisita();
    secao.addEventListener('input', function () {
        window.parent.postMessage({tipo: 'consulta-alterada'}, window.location.origin);
    });
    secao.addEventListener('change', function () {
        window.parent.postMessage({tipo: 'consulta-alterada'}, window.location.origin);
    });
    document.getElementById('consulta-concluir').addEventListener('click', function () {
        window.parent.postMessage({tipo: 'consulta-concluida'}, window.location.origin);
    });
    document.getElementById('consulta-imprimir').addEventListener('click', function () {
        var original = document.getElementById('consulta-conteudo');
        var copia = original.cloneNode(true);
        copia.id = 'consulta-impressao';
        var campos = original.querySelectorAll('input, select, textarea');
        copia.querySelectorAll('input, select, textarea').forEach(function (campo, indice) {
            var origem = campos[indice];
            var valor = origem.value.trim();
            var texto = document.createElement('span');
            texto.className = 'consulta-valor';
            if (origem.type === 'checkbox') {
                texto.textContent = origem.checked ? '☒ ' : '☐ ';
                texto.className = 'consulta-marca';
            } else {
                if (origem.type === 'date' && valor) {
                    var partes = valor.split('-');
                    valor = partes[2] + '/' + partes[1] + '/' + partes[0];
                }
                texto.textContent = valor || '________________________________';
            }
            campo.replaceWith(texto);
        });
        copia.querySelector('.consulta-visita').remove();
        document.body.appendChild(copia);
        try { window.print(); } finally { copia.remove(); }
    });
}());
